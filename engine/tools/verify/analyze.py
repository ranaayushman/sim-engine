"""Verify recorded sim runs against the story, the backend scorer and AlphaEngine.

For each story: static checks of its evidence map against the AlphaEngine tag list; per-run checks that every
decision was captured and the money adds up; the event contract (raw and through an adapter); and scores from
four scorers on the same runs: the repo's score.py rules, an independent recompute from the spec, the backend's
completion endpoint (replay.js + score_replay) and AlphaEngine's run_replay_pipeline on the same replay.
usage (from the repo root, with the backend venv's python, which has alpha_engine + pandas):
  ../alphape-backend-master/venv/bin/python engine/tools/verify/analyze.py laptop_refund pehli_kamaai
Reads engine/reports/verification/runs/<story>/*.json (from play.py), writes engine/reports/verification/<story>/.
BACKEND=<path> overrides where the backend checkout is (default: ../alphape-backend-master)."""
import json, glob, os, sys, uuid as uuidlib, importlib.util, tempfile, shutil, collections
from datetime import datetime, timezone
import pandas as pd

ENGINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # <repo>/engine
BACKEND = os.environ.get('BACKEND') or os.path.join(os.path.dirname(ENGINE), '..', 'alphape-backend-master')
REPORTS = os.path.join(ENGINE, 'reports', 'verification')
if os.environ.get('ALPHA_LIB'): sys.path.insert(0, os.environ['ALPHA_LIB'])
sys.path.insert(0, os.path.join(ENGINE, 'tools'))
import pack as packlib
from alpha_engine.contracts.events import Event, EventType, REQUIRED_PAYLOAD
from alpha_engine.content.catalogue import load_catalogue, load_traits, TRAIT_OF_TAG, COMPUTED_TAGS
import alpha_engine
spec = importlib.util.spec_from_file_location('microtag_engine', os.path.join(BACKEND, 'app/services/microtag_engine.py'))
mte = importlib.util.module_from_spec(spec); spec.loader.exec_module(mte)
load_traits()
sys.path.insert(0, BACKEND)
from app.services import engine_story_completion as esc  # the server's own replay + scoring
FAM = ['PL', 'VE', 'IC', 'RJ', 'FT', 'AD']
BT = {'ImpulseControl': 'IC', 'Planning': 'PL', 'Verification': 'VE', 'RiskJudgement': 'RJ', 'FollowThrough': 'FT', 'Adaptability': 'AD'}


def panel_only(c):
    if isinstance(c, dict):
        if 'seen' in c: return True
        for k in ('any', 'all'):
            if k in c: return all(panel_only(x) for x in c[k])
        if 'not' in c: return panel_only(c['not'])
    return False


def kind_of(cond):
    return 'choice' if cond is None else 'process' if panel_only(cond) else 'state'


def evidence_rows(p, kinds=('choice', 'process')):
    """(scene, option, tag, score, kind, condition): choice evidence (optionally conditional) + scene evidence_after.
    kind: choice (fixed) | process (depends on panels opened) | state (depends on game state). The backend and
    AlphaEngine catalogues can hold choice + process rows; state rows need the facts scorer."""
    rows = []
    for sid, sc in p['scenes'].items():
        for c in sc.get('choices') or []:
            for ev in (c.get('evidence') or []) + (sc.get('evidence_after') or []):
                k = kind_of(ev.get('if'))
                if k in kinds: rows.append((sid, c['id'], ev['tag'], ev['score'], k, ev.get('if')))
    return rows


def outcome_rows(p):
    """(obligation_id, status, tag, score) from every settle effect in the timed checks."""
    out = []
    def walk(effs):
        for e in effs or []:
            if 'settle' in e:
                for ev in e.get('evidence') or []: out.append((e['settle'], e.get('status', 'settled'), ev['tag'], ev['score']))
            for k in ('then', 'else', 'on_ok', 'on_fail'): walk(e.get(k))
    for ev in p.get('schedule') or []: walk(ev.get('then')); walk(ev.get('else'))
    return sorted(set(out))


def _num(x, v):
    if isinstance(x, (int, float)): return x
    if x is None: return 0
    if isinstance(x, str): return float(v.get(x) or 0)
    if 'var' in x: return float(v.get(x['var']) or 0)
    if 'add' in x: return sum(_num(y, v) for y in x['add'])
    if 'sub' in x: return _num(x['sub'][0], v) - sum(_num(y, v) for y in x['sub'][1:])
    if 'mul' in x:
        r = 1
        for y in x['mul']: r *= _num(y, v)
        return r
    if 'min' in x: return min(_num(y, v) for y in x['min'])
    if 'max' in x: return max(_num(y, v) for y in x['max'])
    return 0


def eval_cond(c, facts):
    """The runtime's test(), run on the facts reported with the choice (vars + panels opened)."""
    v, panels = (facts or {}).get('vars') or {}, set((facts or {}).get('panels') or [])
    if c is None: return True
    if isinstance(c, str): return bool(v.get(c))
    if 'all' in c: return all(eval_cond(x, facts) for x in c['all'])
    if 'any' in c: return any(eval_cond(x, facts) for x in c['any'])
    if 'not' in c: return not eval_cond(c['not'], facts)
    if 'seen' in c: return c['seen'] in panels
    val = v.get(c.get('var'))
    if 'eq' in c: return val == c['eq']
    if 'ne' in c: return val != c['ne']
    if 'in' in c: return val in c['in']
    for op, f in (('gt', lambda a, b: a > b), ('gte', lambda a, b: a >= b), ('lt', lambda a, b: a < b), ('lte', lambda a, b: a <= b)):
        if op in c: return f(float(val or 0), _num(c[op], v))
    return bool(val)


BACK = {'attempt_started': 'run_started', 'attempt_completed': 'run_completed', 'scene_rendered': 'choice_presented',
        'choice_committed': 'option_chosen', 'payment_failed': 'payment_declined', 'self_report_answered': 'episode_reflection'}


def normalize(d):
    """A run in either format -> the engine's own event names, contract stream first, telemetry marked _tel.
    Keeps the raw contract stream in d['contract'] for contract checks."""
    ev = d['events']
    if any(e['event_type'] in BACK or e['event_type'] == 'money_path_updated' for e in ev) or d.get('telemetry'):
        d['contract'] = ev
        out = []
        for e in ev:
            e = dict(e); t = e['event_type']
            if t == 'money_path_updated' and 'amount' in (e.get('payload') or {}): t = 'money_received'
            e['event_type'] = BACK.get(t, t); out.append(e)
        for e in d.get('telemetry') or []:
            e = dict(e); e['_tel'] = True; e['client_seq'] = 10 ** 6 + e['client_seq']; out.append(e)
        d['events'] = out
    return d


def score_facts(p, events):
    """Every rule, scored from what the engine reports: exposure chances as the engines count them, the chosen
    option's rows (fixed, panel and state conditions) evaluated on choice_committed.facts, and timed outcomes
    from obligation_settled. This is what AlphaEngine would score once it evaluates story conditions."""
    rows = evidence_rows(p, kinds=('choice', 'process', 'state'))
    can = collections.defaultdict(set)
    for sid, oid, tag, sc, kind, cond in rows: can[(sid, oid)].add(tag)
    chances, net = collections.Counter(), collections.Counter()
    shown = {}
    for e in sorted(events, key=lambda e: e['client_seq']):
        if e.get('_tel'): continue
        if e['event_type'] == 'choice_presented' and e['scene_id'] in p['scenes']:
            shown.setdefault(e['scene_id'], [o['option_id'] for o in e['options_rendered'] or []])
        if e['event_type'] == 'option_chosen' and e['scene_id'] in p['scenes']:
            facts = (e.get('payload') or {}).get('facts')
            if facts is None: continue
            per = {}
            for s2, o2, tag, sc, kind, cond in rows:
                if s2 == e['scene_id'] and o2 == e['option_id'] and eval_cond(cond, facts):
                    per[tag] = max(-1, min(1, per.get(tag, 0) + sc)) if tag in per else sc
            for t, v in per.items(): net[t] += v
        if e['event_type'] == 'obligation_settled':
            pl = e.get('payload') or {}
            for ob, st, tag, sc in outcome_rows(p):
                if ob == pl.get('obligation_id') and st == pl.get('status'): net[tag] += sc; chances[tag] += 1
    for sid, vis in shown.items():
        for t in set().union(*[can[(sid, o)] for o in vis]) if vis else set(): chances[t] += 1
    return tags_to_traits({t: (net[t], chances[t]) for t in set(chances) | set(net)})


def seen_holds(cond, opened):
    if cond is None: return True
    if 'seen' in cond: return cond['seen'] in opened
    if 'not' in cond: return not seen_holds(cond['not'], opened)
    if 'any' in cond: return any(seen_holds(c, opened) for c in cond['any'])
    if 'all' in cond: return all(seen_holds(c, opened) for c in cond['all'])
    raise ValueError(cond)


def AE_COND(cond):
    """AlphaEngine has one panel vocabulary (inspect / not yet); a negated condition maps to 'not yet'.
    Counting conditions (exactly one panel, two or more) have no equivalent and are approximated."""
    if cond is None: return ''
    return 'no_inspect_tap_yet' if 'not' in cond else 'any_inspect_tap_logged'


import re as _re
_NOTE = _re.compile(r'^\[([+-]?\d)\]\s*')


def note_scores(p):
    """(tag, note without its score) -> score, from the story; player builds ship notes without the score"""
    out = {}
    def walk(x):
        if isinstance(x, list):
            for y in x: walk(y)
        elif isinstance(x, dict):
            m = _NOTE.match(x['note']) if 'tag' in x and isinstance(x.get('note'), str) else None
            if m: out[(x['tag'], x['note'][m.end():])] = int(m.group(1))
            for y in x.values(): walk(y)
    walk(p)
    return out


def score_runtime(p, events):
    """The story's full scoring intent: runtime tags whose note starts with [+1] / [0] / [-1]
    (choice tags, scene tags_after and timed-check outcomes). One note = one chance."""
    tags = collections.defaultdict(lambda: [0, 0]); scores = note_scores(p)
    ev = sorted(events, key=lambda e: e['client_seq'])
    for e in ev:
        if e['event_type'] != 'tag_observed': continue
        t, note = e['payload']['tag'], e['payload'].get('note') or ''
        m = _NOTE.match(note)  # runs recorded before builds stripped the score still carry it
        score = int(m.group(1)) if m else scores.get((t, note))
        if score is None: continue
        tags[t][0] += score; tags[t][1] += 1
    # a rule whose condition didn't hold (e.g. "+1 if the terms were opened") is still a chance: 0, never missing
    picks = [i for i, e in enumerate(ev) if e['event_type'] == 'option_chosen' and e.get('scene_id') in p['scenes']]
    for k, i in enumerate(picks):
        e = ev[i]; sc = p['scenes'][e['scene_id']]
        c = next((c for c in sc.get('choices') or [] if c['id'] == e['option_id']), {})
        mentioned = {t['tag'] for t in (c.get('tags') or []) + (sc.get('tags_after') or []) if _NOTE.match(t.get('note') or '')}
        fired = {x['payload']['tag'] for x in ev if x['event_type'] == 'tag_observed' and x.get('scene_id') == e['scene_id']}
        for t in mentioned - fired: tags[t][1] += 1
    return tags_to_traits({t: tuple(v) for t, v in tags.items()})


# ---------------- scorers ----------------
def score_spec(p, events):
    """Independent recompute from the story + events, by the spec both backend scorers implement:
    a chance is a scene the player was shown where some on-screen option can score the tag; the net is
    the chosen option's evidence (panel-conditional rows use the panels opened in that scene)."""
    rows = evidence_rows(p)
    can = collections.defaultdict(set)
    for sid, oid, tag, sc, kind, cond in rows: can[(sid, oid)].add(tag)
    shown, opened, chosen = {}, collections.defaultdict(set), {}
    for e in sorted(events, key=lambda e: e['client_seq']):
        if e['event_type'] == 'choice_presented' and e['scene_id'] in p['scenes']:
            shown.setdefault(e['scene_id'], [o['option_id'] for o in e['options_rendered'] or []])
        if e['event_type'] == 'panel_opened': opened[e['scene_id']].add(e['payload']['panel'])
        if e['event_type'] == 'option_chosen' and e['scene_id'] in p['scenes']: chosen[e['scene_id']] = e['option_id']
    chances, net = collections.Counter(), collections.Counter()
    for sid, vis in shown.items():
        for t in set().union(*[can[(sid, o)] for o in vis]) if vis else set(): chances[t] += 1
    for sid, oid in chosen.items():
        per = {}
        for s2, o2, tag, sc, kind, cond in rows:
            if s2 == sid and o2 == oid and seen_holds(cond, opened[sid]):  # rows are choice/process only
                per[tag] = max(-1, min(1, per.get(tag, 0) + sc)) if tag in per else sc
        for t, v in per.items(): net[t] += v
    return tags_to_traits({t: (net[t], chances[t]) for t in set(chances) | set(net)})


def score_repo(p, events):
    """engine/tools/score.py's rules (counts a chance only where the chosen option carries evidence)."""
    seen, ch = collections.defaultdict(set), {}
    for e in sorted(events, key=lambda e: e['client_seq']):
        sc = e['scene_id']
        if e['event_type'] == 'panel_opened': seen[sc].add(e['payload']['panel'])
        if e['event_type'] != 'option_chosen' or sc not in p['scenes']: continue
        choice = next((c for c in p['scenes'][sc].get('choices', []) if c['id'] == e['option_id']), None)
        for ev in (choice or {}).get('evidence', []): ch[(sc, ev['tag'])] = max(-1, min(1, ev['score']))
        for ev in p['scenes'][sc].get('evidence_after', []):
            if seen_holds(ev.get('if'), seen[sc]): ch[(sc, ev['tag'])] = max(-1, min(1, ev['score']))
    tags = collections.defaultdict(lambda: [0, 0])
    for (sc, t), v in ch.items(): tags[t][0] += v; tags[t][1] += 1
    return tags_to_traits({t: tuple(v) for t, v in tags.items()})


def tags_to_traits(tags):
    out = {'tags': {t: {'net': n, 'chances': c} for t, (n, c) in tags.items()}, 'traits': {}}
    for f in FAM:
        ts = {t: v for t, v in tags.items() if t.startswith(f + '.')}
        n = sum(v[0] for v in ts.values()); c = sum(v[1] for v in ts.values())
        out['traits'][f] = {'net': n, 'chances': c, 'score': round((n / c + 1) * 50, 1) if c else None,
                            'enough': c >= 5 and sum(1 for v in ts.values() if v[1] > 0) >= 2}
    return out


def backend_catalog(p, folder):
    """Export the story's evidence to the backend's content/microtag day-file format."""
    os.makedirs(folder, exist_ok=True)
    idx = json.load(open(os.path.join(BACKEND, 'content/microtag/index.json')))
    scenes = []
    for sid, sc in p['scenes'].items():
        if not sc.get('choices'): continue
        opts = []
        for c in sc['choices']:
            scores = [dict({'tag_id': ev['tag'], 'score': ev['score']}, **({'when': AE_COND(ev['if'])} if ev.get('if') else {}))
                      for ev in (c.get('evidence') or []) + (sc.get('evidence_after') or []) if kind_of(ev.get('if')) != 'state']
            opts.append({'option_id': f'{sid}-{c["id"]}', 'label': c['text'], 'scores': scores})
        # panels aren't options: list them as inspect taps so the backend credits opening them
        pre = ([{'event_type': 'inspect', 'option_ids': [f'{sid}-panel-{x["id"]}' for x in sc['panels']]}]
               if sc.get('panels') else [])
        scenes.append({'choice_point_id': sid, 'interaction_type': 'scored_choice', 'options': opts,
                       'prerequisites': pre})
    for d in range(1, 9):
        json.dump({'schema_version': 1, 'day': d, 'scenes': scenes if d == 1 else [], 'computed_rules': [], 'micro_tags': []},
                  open(os.path.join(folder, f'day{d}-micro-tag.json'), 'w'))
    json.dump(idx, open(os.path.join(folder, 'index.json'), 'w'))
    return folder


def replay_files(name):
    """the files the server would replay with: this story (with its scoring), runtime.js and replay.js"""
    from pathlib import Path
    return {'story': Path(packlib.story_path(name)), 'runtime': Path(ENGINE, 'core', 'runtime.js'), 'replay': Path(ENGINE, 'tools', 'replay.js')}


def score_server(p, events, files, attempt):
    """The completion endpoint's scoring: replay.js, then AlphaEngine via the backend's score_replay.
    Returns (backend, alpha, problems); a replay the server would refuse scores nothing."""
    rep = esc.replay_attempt(files, sorted(events, key=lambda e: e['client_seq']))
    if not rep.get('ok'):
        return {'tags': {}, 'traits': {}, 'skipped': []}, {'tags': {}, 'traits': {}}, rep.get('problems') or ['replay failed']
    release = {'content_version': p['meta']['content_version'], 'set_code': p['meta'].get('set_code'),
               'tag_catalog_version': p['meta'].get('tag_catalog_version')}
    profile, tags, _, _ = esc.score_replay(rep, 'verify', attempt, release)
    btags = {t: {'net': v['net'], 'chances': v['chances']} for t, v in tags.items() if v['chances'] or v['net']}
    net = collections.Counter()
    for t, v in tags.items(): net[BT.get(v['trait'], v['trait'])] += v['net']
    btraits = {BT.get(n, n): {'net': net[BT.get(n, n)], 'chances': v['chances'], 'score': v['score'], 'band': v['band'],
                              'enough': v['chances'] > 0} for n, v in profile['traits']['by_trait'].items()}
    from alpha_engine.pipeline import run_replay_pipeline
    t = run_replay_pipeline([{'replay': rep, 'uuid': 'verify', 'attempt_id': attempt}], run_id=attempt)
    atags = {x.micro_tag: {'net': int(x.net), 'chances': int(x.opportunities)} for x in t.tag_scores.itertuples()}
    atraits = {x.trait: {'net': int(x.net), 'chances': int(x.opportunities), 'score': None if pd.isna(x.score) else round(float(x.score), 1),
                         'band': x.band, 'enough': bool(x.enough_evidence)} for x in t.trait_scores.itertuples()}
    return {'tags': btags, 'traits': btraits, 'skipped': []}, {'tags': atags, 'traits': atraits}, []


# ---------------- contract ----------------
MAP = {'run_started': 'attempt_started', 'run_completed': 'attempt_completed', 'choice_presented': 'scene_rendered',
       'option_chosen': 'choice_committed', 'panel_opened': 'panel_opened', 'panel_closed': 'panel_closed',
       'payment_confirmed': 'payment_confirmed', 'payment_declined': 'payment_failed', 'money_received': 'money_path_updated',
       'episode_reflection': 'self_report_answered'}


def raw_valid(e):
    """Every reason AlphaEngine's Event model rejects one of our raw events, as field names."""
    from pydantic import ValidationError
    try:
        Event(**{k: e.get(k) for k in Event.model_fields if k in e}); return []
    except ValidationError as ex:
        return sorted({'.'.join(str(x) for x in er['loc']) + ': ' + er['type'] for er in ex.errors()})


def adapt(p, events, person):
    """Our events -> AlphaEngine contract rows. Returns (valid rows, unmapped types, invalid)."""
    out, unmapped, invalid = [], collections.Counter(), []
    step, ordered = 0, sorted(events, key=lambda e: e['client_seq'])
    last_bal = p['meta']['start'].get('balance', 0)
    rendered_at = {}
    for e in ordered:
        if e.get('_tel'): unmapped[e['event_type'] + ' (telemetry)'] += 1; continue
        t = MAP.get(e['event_type'])
        if not t: unmapped[e['event_type']] += 1; continue
        pl = dict(e.get('payload') or {})
        sc = e.get('scene_id')
        if t == 'attempt_started': pl.update(form_id=p['meta']['id'], content_version=p['meta']['content_version'], route_seed=0)
        if t == 'attempt_completed': pl.update(close_reason='completed', final_cash=pl.get('balance'))
        if t == 'scene_rendered':
            if sc not in p['scenes']: unmapped['choice_presented(non-story screen)'] += 1; continue
            step += 1
            pl.update(option_ids_in_display_order=[o['option_id'] for o in e['options_rendered'] or []], balance=pl.get('balance', last_bal),
                      obligations_due=0, panels=[x['id'] for x in p['scenes'][sc].get('panels') or []])
            rendered_at[sc] = step
        if t in ('panel_opened', 'panel_closed'):  # ponytail: AlphaEngine only knows panel ids terms/inspect/ask*
            pl.update(panel_id='inspect', story_panel=pl.get('panel'), dwell_ms=pl.get('ms_open', 0))
        if t == 'choice_committed':
            if sc not in p['scenes']: unmapped['option_chosen(non-story screen)'] += 1; continue
            pl.update(option_id=e['option_id'], ms_since_render=pl.get('ms_to_decide') or 0, amount=pl.get('cost') or None)
        if t == 'payment_confirmed': pl.update(transaction_id=e['event_id'], amount=pl.get('amount'), currency='INR'); last_bal = pl.get('balance_after', last_bal)
        if t == 'payment_failed': pl.update(reason='insufficient_balance')
        if t == 'money_path_updated': pl.update(sim_day=e.get('sim_day'), balance_end=pl.get('balance_after'), credit_outstanding=0, pots={}); last_bal = pl.get('balance_after', last_bal)
        if t == 'self_report_answered': pl.update(instrument='episode_reflection', item_id=str(pl.get('episode')), value=pl.get('answer'))
        row = dict(event_id=e['event_id'], source='test', uuid=person, attempt_id=e['attempt_id'], session_id=e['session_id'],
                   client_seq=e['client_seq'], event_type=t, scene_id=sc, option_id=e.get('option_id') if t == 'choice_committed' else None,
                   step_no=rendered_at.get(sc) if sc in rendered_at else None, sim_day=e.get('sim_day'),
                   occurred_at=e['occurred_at'], content_version=p['meta']['content_version'], schema_version='1.0.0', venue='app', payload=pl)
        try:
            out.append(Event(**row).to_row())
        except Exception as ex:
            invalid.append((t, str(ex)[:160]))
    return out, unmapped, invalid


def ae_catalogue(p, path):
    rows = [{'scene_id': sid, 'option_id': oid, 'micro_tag': tag, 'score': sc, 'evidence_kind': kind,
             'condition': AE_COND(cond), 'gate': '', 'note': ''} for sid, oid, tag, sc, kind, cond in evidence_rows(p)]
    pd.DataFrame(rows).to_csv(path, index=False)
    return load_catalogue(path)


# ---------------- per-run capture checks ----------------
def check_run(p, d):
    ev = sorted(d['events'], key=lambda e: e['client_seq'])
    probs = []
    seqs = [e['client_seq'] for e in ev if not e.get('_tel')]
    if seqs != list(range(seqs[0], seqs[0] + len(seqs))): probs.append('client_seq has gaps or repeats')
    if len({e['event_id'] for e in ev}) != len(ev): probs.append('duplicate event_id')
    if len({e['attempt_id'] for e in ev}) != 1: probs.append('more than one attempt_id')
    presented, chosen = [], []
    open_scene = None
    for e in ev:
        if e['event_type'] == 'choice_presented' and e['scene_id'] in p['scenes'] and p['scenes'][e['scene_id']].get('choices'):
            if open_scene and open_scene not in [c[0] for c in chosen]: probs.append(f'{open_scene}: presented but no choice recorded before {e["scene_id"]}')
            open_scene = e['scene_id']; presented.append((e['scene_id'], [o['option_id'] for o in e['options_rendered'] or []]))
            bad = [o['option_id'] for o in e['options_rendered'] or [] if o['option_id'] not in {c['id'] for c in p['scenes'][e['scene_id']]['choices']}]
            if bad: probs.append(f'{e["scene_id"]}: rendered option ids not in story {bad}')
        if e['event_type'] == 'option_chosen':
            sc = e['scene_id']
            if sc not in p['scenes']: probs.append(f'option_chosen for unknown scene {sc}'); continue
            if e['option_id'] not in {c['id'] for c in p['scenes'][sc].get('choices') or []}: probs.append(f'{sc}: chosen option {e["option_id"]} not in story')
            if not presented or presented[-1][0] != sc or e['option_id'] not in presented[-1][1]: probs.append(f'{sc}: {e["option_id"]} chosen without being shown')
            chosen.append((sc, e['option_id']))
    entered = [e['scene_id'] for e in ev if e['event_type'] == 'scene_entered']
    decision_scenes = [s for s in entered if p['scenes'].get(s, {}).get('choices')]
    missing = [s for s in decision_scenes if s not in {c[0] for c in chosen}]
    if missing: probs.append(f'decision scenes entered without a recorded choice: {missing}')
    # money
    start = p['meta']['start'].get('balance', 0)
    led = d['ledger']; run_bal = start; neg = False
    for l in led:
        run_bal += l['a']; neg = neg or run_bal < 0
    if run_bal != d['bal']: probs.append(f'ledger sums to {run_bal} but final balance is {d["bal"]}')
    if neg: probs.append('balance went negative')
    n_pay = sum(1 for e in ev if e['event_type'] == 'payment_confirmed'); n_debit = sum(1 for l in led if l['a'] < 0)
    n_cred = sum(1 for e in ev if e['event_type'] == 'money_received'); n_credit = sum(1 for l in led if l['a'] > 0)
    if n_pay != n_debit: probs.append(f'{n_debit} debits in ledger but {n_pay} payment_confirmed events')
    if n_cred != n_credit: probs.append(f'{n_credit} credits in ledger but {n_cred} money_received events')
    paid = sum(e['payload']['amount'] for e in ev if e['event_type'] == 'payment_confirmed')
    if paid != -sum(l['a'] for l in led if l['a'] < 0): probs.append('payment_confirmed amounts != ledger debits')
    done = [e for e in ev if e['event_type'] == 'run_completed']
    if not done: probs.append('no run_completed')
    elif done[-1]['payload'].get('ending') != d['ending']: probs.append(f'run_completed ending {done[-1]["payload"].get("ending")} != story ending {d["ending"]}')
    tags = {e['payload']['tag'] for e in ev if e['event_type'] == 'tag_observed'}
    unk = sorted(t for t in tags if t not in TRAIT_OF_TAG)
    if unk: probs.append(f'tags not in AlphaEngine traits.yaml: {unk}')
    if d.get('page_errors'): probs.append(f'page errors: {d["page_errors"][:2]}')
    if d.get('result') != 'ok': probs.append(f'run did not finish: {d.get("result")}')
    return {'decisions': len(chosen), 'presented': len(presented), 'events': len(ev), 'problems': probs,
            'chosen': chosen, 'ledger_ok': run_bal == d['bal'], 'payments': n_pay, 'credits': n_cred}


def main(name):
    p = packlib.load(name)
    runs = [normalize(json.load(open(f))) for f in sorted(glob.glob(os.path.join(REPORTS, 'runs', name, '*.json')))]
    out = os.path.join(REPORTS, name); os.makedirs(out, exist_ok=True)
    R = {'story': name, 'content_version': p['meta']['content_version'], 'alpha_engine': alpha_engine.__version__,
         'engine_version': alpha_engine.ENGINE_VERSION, 'runs': len(runs)}
    # static
    rows = evidence_rows(p)
    tags_used = sorted({r[2] for r in rows})
    R['static'] = {'scenes': len(p['scenes']), 'decision_scenes': sum(1 for s in p['scenes'].values() if s.get('choices')),
                   'options': sum(len(s.get('choices') or []) for s in p['scenes'].values()),
                   'scored_options': len({(r[0], r[1]) for r in rows if r[4] == 'choice'}),
                   'unscored_options': [f'{sid}.{c["id"]}' for sid, s in p['scenes'].items() for c in s.get('choices') or [] if not c.get('evidence')],
                   'tags_used': tags_used, 'tags_not_in_alpha': [t for t in tags_used if t not in TRAIT_OF_TAG],
                   'computed_tags_scored_as_choices': [t for t in tags_used if t in COMPUTED_TAGS],
                   'process_rows': sum(1 for r in rows if r[4] == 'process')}
    cat = ae_catalogue(p, os.path.join(out, 'alpha_catalogue.csv'))
    R['static']['alpha_catalogue'] = {'rows': len(cat.rows), 'loaded_ok': True, 'version': cat.version}
    ver = 'sim_' + name
    mte.CATALOG_DIRS[ver] = __import__('pathlib').Path(backend_catalog(p, os.path.join(out, 'backend_catalog')))
    mte._option_index.cache_clear() if hasattr(mte._option_index, 'cache_clear') else None
    R['static']['backend_catalog_errors'] = [e for d in mte.load_all_days(ver) for e in mte.validate_day_file(d)]
    files = replay_files(name)
    # per run
    per = []; all_rows = []; option_hits = collections.Counter(); endings = collections.Counter(); scenes_seen = collections.Counter()
    raw_invalid = collections.Counter(); raw_any = {}; unmapped_all = collections.Counter(); adapt_invalid = []
    for i, d in enumerate(runs):
        c = check_run(p, d)
        person = str(uuidlib.uuid5(uuidlib.NAMESPACE_URL, f'{name}-{i}'))
        for e in d.get('contract') or [x for x in d['events'] if not x.get('_tel')]:
            for err in raw_valid(e): raw_invalid[err] += 1
            raw_any[e['event_type']] = raw_any.get(e['event_type'], 0) + (1 if raw_valid(e) else 0)
        rows_ok, unm, inv = adapt(p, d['events'], person)
        unmapped_all.update(unm); adapt_invalid += inv; all_rows += rows_ok
        for sc, oid in c['chosen']: option_hits[(sc, oid)] += 1; scenes_seen[sc] += 1
        endings[d['ending']] += 1
        sp, rp, rt, fx = score_spec(p, d['events']), score_repo(p, d['events']), score_runtime(p, d['events']), score_facts(p, d['events'])
        be, al, rprob = score_server(p, d['events'], files, d['events'][0]['attempt_id'])
        c['problems'] = c['problems'] + [f'replay refused: {x}' for x in rprob]
        per.append({'alpha': al, 'run': i, 'avatar': d['f'].get('avatar'), 'ending': d['ending'], 'balance': d['bal'], **{k: v for k, v in c.items() if k != 'chosen'},
                    'spec': sp, 'repo': rp, 'backend': be, 'runtime': rt, 'facts': fx, 'attempt_id': d['events'][0]['attempt_id'], 'person': person})
    # backend and alpha are both the server's replay path (score_server); the catalogue exports above are
    # only checked for loading, since their formats can't express "opened this panel" (AE_COND)
    R['contract'] = {'raw_events': sum(len(d['events']) for d in runs), 'raw_rejected_events': sum(raw_any.values()), 'raw_rejection_reasons': dict(raw_invalid.most_common(12)), 'our_event_types_not_in_alpha_allowlist': sorted({t for t in raw_any} - {x.value for x in EventType}),
                     'adapted_valid': len(all_rows), 'adapted_invalid': adapt_invalid[:10], 'unmapped_types': dict(unmapped_all)}
    R['coverage'] = {'options_total': R['static']['options'], 'options_played': len(option_hits),
                     'options_never_played': [f'{s}.{c["id"]}' for s, sc in p['scenes'].items() for c in sc.get('choices') or [] if (s, c['id']) not in option_hits],
                     'decision_scenes_reached': len({s for s, _ in option_hits}), 'endings': dict(endings),
                     'endings_defined': [e['id'] for e in p['endings']]}
    # agreement
    def agree(a, b, key):
        same = tot = 0; diffs = []
        for r in per:
            for f in FAM:
                x, y = r[a]['traits'].get(f, {}), r[b]['traits'].get(f, {})
                if not x.get('chances') and not y.get('chances'): continue
                tot += 1
                if (x.get('net'), x.get('chances')) == (y.get('net'), y.get('chances')): same += 1
                elif len(diffs) < 6: diffs.append({'run': r['run'], 'trait': f, a: (x.get('net'), x.get('chances')), b: (y.get('net'), y.get('chances'))})
        return {'trait_rows': tot, 'identical_net_and_chances': same, 'examples': diffs}
    R['agreement'] = {'note': 'backend = the completion endpoint (replay.js + score_replay); alpha = AlphaEngine run_replay_pipeline on the same replay; spec = independent recompute; runtime = [+1]/[0]/[-1] tag notes; repo = engine/tools/score.py', 'spec_vs_backend': agree('spec', 'backend', ''), 'spec_vs_alpha': agree('spec', 'alpha', ''),
                      'backend_vs_alpha': agree('backend', 'alpha', ''), 'spec_vs_repo_score_py': agree('spec', 'repo', ''), 'runtime_vs_spec': agree('runtime', 'spec', ''), 'runtime_vs_backend': agree('runtime', 'backend', ''), 'runtime_vs_alpha': agree('runtime', 'alpha', ''), 'runtime_vs_facts': agree('runtime', 'facts', '')}
    def tag_agree(a, b):
        out = {}
        for t in sorted({t for r in per for t in r[a]['tags']} | {t for r in per for t in r[b]['tags']}):
            same = sum((r[a]['tags'].get(t, {}).get('net', 0), r[a]['tags'].get(t, {}).get('chances', 0)) ==
                       (r[b]['tags'].get(t, {}).get('net', 0), r[b]['tags'].get(t, {}).get('chances', 0)) for r in per)
            out[t] = f'{same}/{len(per)}'
        return out
    R['tag_agreement'] = {'runtime_vs_facts': tag_agree('runtime', 'facts'), 'runtime_vs_backend': tag_agree('runtime', 'backend'), 'runtime_vs_alpha': tag_agree('runtime', 'alpha'), 'runtime_vs_spec': tag_agree('runtime', 'spec')}
    R['backend_skipped_rules'] = collections.Counter(f'{s["tag_id"]} when {s["when"]}' for r in per for s in r['backend']['skipped']).most_common(8)
    R['runs_detail'] = per
    json.dump(R, open(os.path.join(out, 'report.json'), 'w'), ensure_ascii=False, indent=1, default=str)
    pd.DataFrame([{'run': r['run'], 'avatar': r['avatar'], 'ending': r['ending'], 'final_balance': r['balance'], 'events': r['events'],
                   'decision_scenes_shown': r['presented'], 'decisions_captured': r['decisions'], 'payments': r['payments'],
                   'credits': r['credits'], 'ledger_ok': r['ledger_ok'], 'problems': '; '.join(r['problems'])} for r in per]
                 ).to_csv(os.path.join(out, 'runs.csv'), index=False)
    pd.DataFrame([{'run': r['run'], 'trait': f, 'scorer': sc, 'net': r[sc]['traits'].get(f, {}).get('net'),
                   'chances': r[sc]['traits'].get(f, {}).get('chances'), 'score': r[sc]['traits'].get(f, {}).get('score'),
                   'band': r[sc]['traits'].get(f, {}).get('band'), 'enough': r[sc]['traits'].get(f, {}).get('enough')}
                  for r in per for f in FAM for sc in ('runtime', 'facts', 'spec', 'backend', 'alpha', 'repo')]).to_csv(os.path.join(out, 'traits_by_scorer.csv'), index=False)
    pd.DataFrame([{'scene_id': s, 'option_id': c['id'], 'times_chosen': option_hits.get((s, c['id']), 0)}
                  for s, sc in p['scenes'].items() for c in sc.get('choices') or []]).to_csv(os.path.join(out, 'option_coverage.csv'), index=False)
    print(json.dumps({k: v for k, v in R.items() if k != 'runs_detail'}, ensure_ascii=False, indent=1, default=str)[:6000])
    print('problems per run:', [(r['run'], r['problems']) for r in per if r['problems']])


if __name__ == '__main__':
    for n in sys.argv[1:]: main(n)
