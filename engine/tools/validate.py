"""Check a story pack before it ships: every link resolves, every option has an id and evidence,
every tag is in the catalog, every scheduled event exists. Exit code 1 on any error.
usage: python3 engine/tools/validate.py              (every story)
       python3 engine/tools/validate.py pehli_kamaai"""
import glob, itertools, json, os, re, sys
import pack as packlib
CATALOG = {"PL.allocation", "PL.buffer", "PL.obligation", "PL.recurring", "PL.liquidity", "PL.future_income",
           "VE.cost", "VE.terms", "VE.investigate", "VE.source", "VE.redflag", "VE.proportion",
           "IC.status", "IC.offer", "IC.restraint", "IC.delay",
           "RJ.leverage", "RJ.affordability", "RJ.loss_response", "RJ.understanding",
           "FT.rule", "FT.adherence", "FT.delay",
           "AD.revision", "AD.sunk_cost", "AD.shock", "AD.learning"}
ROOMS = {"bedroom", "kitchen", "living", "rooftop", "balcony", "street", "cafe", "shop", "home"}
OBJECTS = {"laptop", "menu", "counter", "window"}
PLAYER = {"avatar", "gender"}  # who the player is may change words, never what they can do or how they're scored
OPS = ("eq", "ne", "gt", "gte", "lt", "lte")


def fnum(x):
  """JavaScript Number(x)||0"""
  try: f = float(x or 0)
  except (TypeError, ValueError): return 0.0
  return 0.0 if f != f else f


def num(x, v):
  """runtime.js num()"""
  if isinstance(x, (int, float)): return x
  if x is None: return 0
  if isinstance(x, str): return fnum(v.get(x))
  if "var" in x: return fnum(v.get(x["var"]))
  if "add" in x: return sum(num(y, v) for y in x["add"])
  if "sub" in x: return num(x["sub"][0], v) - sum(num(y, v) for y in x["sub"][1:])
  if "min" in x: return min(num(y, v) for y in x["min"])
  if "max" in x: return max(num(y, v) for y in x["max"])
  if "mul" in x:
      r = 1
      for y in x["mul"]: r *= num(y, v)
      return r
  return 0


def holds(c, v):
  """runtime.js test(); a panel's state is the name seen.<panel id>"""
  if c is None: return True
  if isinstance(c, str): return bool(v.get(c))
  if "all" in c: return all(holds(x, v) for x in c["all"])
  if "any" in c: return any(holds(x, v) for x in c["any"])
  if "not" in c: return not holds(c["not"], v)
  if "seen" in c: return bool(v.get("seen." + c["seen"]))
  val = v.get(c.get("var"))
  if "eq" in c: return val == c["eq"]
  if "ne" in c: return val != c["ne"]
  if "in" in c: return val in c["in"]
  for op, f in (("gt", float.__gt__), ("gte", float.__ge__), ("lt", float.__lt__), ("lte", float.__le__)):
      if op in c: return f(fnum(val), float(num(c[op], v)))
  return bool(val)


def refs(x, out):
  """every state name a condition or amount reads"""
  if isinstance(x, str): out.add(x)
  elif isinstance(x, list):
      for y in x: refs(y, out)
  elif isinstance(x, dict):
      if "var" in x: out.add(x["var"])
      if "seen" in x: out.add("seen." + x["seen"])
      for k in ("all", "any", "add", "sub", "min", "max", "mul", "in"): refs(x.get(k) if k != "in" else None, out)
      if "not" in x: refs(x["not"], out)
      for k in OPS:
          if isinstance(x.get(k), dict): refs(x[k], out)
  return out


def player_refs(x, where, err):
  """no condition or amount outside spoken lines may read who the player is"""
  if isinstance(x, list):
      for y in x: player_refs(y, where, err)
  elif isinstance(x, dict):
      for k, y in x.items():
          if k in ("lines", "say"): continue
          if (k == "var" and y in PLAYER) or (k in ("if", "not") and isinstance(y, str) and y in PLAYER) or (k in ("all", "any") and isinstance(y, list) and set(i for i in y if isinstance(i, str)) & PLAYER):
              err.append(f"{where}: reads the player's {y if isinstance(y, str) else 'avatar'}; who the player is may change words only")
          player_refs(y, where, err)


def stuck_state(choices, cap=20000):
  """a state (balance included) where options are shown but none is affordable, else None"""
  conds = [c.get("if") for c in choices]; costs = [c.get("cost") for c in choices]
  names = refs(conds + costs, set()) - {"bal"}
  vals = {n: {None, False, True, 0, "", "__other__"} for n in names}
  def lits(c):
      if isinstance(c, list):
          for y in c: lits(y)
      elif isinstance(c, dict):
          for k in ("all", "any"): lits(c.get(k))
          if "not" in c: lits(c["not"])
          n = c.get("var")
          if n in vals:
              for k in ("eq", "ne"):
                  if k in c: vals[n].add(c[k])
              for y in c.get("in") or []: vals[n].add(y)
              for k in ("gt", "gte", "lt", "lte"):
                  if isinstance(c.get(k), (int, float)): vals[n] |= {c[k] - 1, c[k], c[k] + 1}
  lits(conds)
  order = sorted(vals); combos = 1
  for n in order: combos *= len(vals[n])
  if combos > cap: return "too many states to check"
  for combo in itertools.product(*(list(vals[n]) for n in order)):
      v = dict(zip(order, combo))
      edges = {0}
      def amounts(c):
          if isinstance(c, list):
              for y in c: amounts(y)
          elif isinstance(c, dict):
              for k in ("all", "any"): amounts(c.get(k))
              if "not" in c: amounts(c["not"])
              for k in ("gt", "gte", "lt", "lte"):
                  if k in c and c.get("var") == "bal": edges.add(num(c[k], v))
      amounts(conds)
      edges |= {num(x, {**v, "bal": 0}) for x in costs if x is not None}
      for bal in {b + d for b in edges for d in (-1, 0, 1) if b + d >= 0}:
          v["bal"] = bal
          shown = [(c, num(c.get("cost"), v)) for c in choices if holds(c.get("if"), v)]
          if shown and all(cost > bal for _, cost in shown): return {k: x for k, x in v.items() if x not in (None, "__other__")}
  return None


def check(name):
  p = packlib.load(name)
  err, warn = [], []; rooms = set(ROOMS)
  scenes = p["scenes"]; events = {e["id"] for e in p.get("schedule", [])}
  speakers = {c["speaker"] for c in p["cast"]}
  # custom art: files are relative to the pack; a custom room adds itself and its objects to the lists above
  def need_file(f, where):
      if not os.path.isfile(f): err.append(f"{where}: art file not found: {os.path.relpath(f)}")
  for c in p["cast"]:
      for key in ("art", "art_f"):
          if c.get(key):
              if "neutral" not in c[key]: err.append(f"characters/{c['id']}: {key} needs a 'neutral' picture")
              for feel, f in c[key].items():
                  if feel not in ("neutral", "happy", "worried", "surprised", "annoyed", "sad", "thinking", "embarrassed"): err.append(f"characters/{c['id']}: unknown feeling {feel}")
                  need_file(f, f"characters/{c['id']}")
  ROOM_OBJ = {}
  for rn, ra in p["room_art"].items():
      for label in (ra.get("spots") or {}):
          if label not in (p.get("rooms") or {}).get(rn, {}): warn.append(f"backgrounds/{rn}: spot '{label}' has no words in rooms.{rn}, so it's hidden")
      rooms.add(rn); ROOM_OBJ[rn] = set((ra.get("objects") or {}).keys())
      if "image" not in ra: err.append(f"backgrounds/{rn}: no image"); continue
      for t, f in ra["image"].items():
          if t not in ("day", "eve", "night"): err.append(f"backgrounds/{rn}: time must be day, eve or night, not {t}")
          need_file(f, f"backgrounds/{rn}")
      for nm, xy in list((ra.get("objects") or {}).items()) + list((ra.get("spots") or {}).items()):
          if not (isinstance(xy, list) and len(xy) == 2 and all(0 <= v <= 100 for v in xy)): err.append(f"backgrounds/{rn}.{nm}: position must be [x%, y%]")
  def targets(nx):
      if not nx: return []
      if isinstance(nx, str): return [nx]
      return [r["go"] for r in nx]
  def walk_effects(effs, where, auto=False):
      for e in effs or []:
          if "pay" in e and "on_fail" not in e and e["pay"] != {"var": "bal"}:  # paying what you have can't fail
              # a charge the player didn't pick must say what happens when it fails
              (err if auto else warn).append(f"{where}: pay '{e.get('label')}' has no on_fail")
          if "schedule" in e and e["schedule"] not in events: err.append(f"{where}: unknown event {e['schedule']}")
          if "cancel" in e and e["cancel"] not in events: err.append(f"{where}: unknown event {e['cancel']}")
          if "tag" in e and e["tag"] not in CATALOG: err.append(f"{where}: tag {e['tag']} not in catalog")
          if "settle" in e:
              for ev in e.get("evidence", []):
                  if ev["tag"] not in CATALOG: err.append(f"{where}: settle evidence tag {ev['tag']} not in catalog")
                  if ev["score"] not in (-1, 0, 1): err.append(f"{where}: settle score must be -1, 0 or 1")
          for k in ("then", "else", "on_ok", "on_fail"): walk_effects(e.get(k), where, auto)
  for s in p["meta"]["start"].get("schedule", []):
      if s not in events: err.append(f"start: unknown event {s}")
  player_refs(p.get("schedule", []), "schedule", err); player_refs(p.get("endings", []), "endings", err)
  for e in p.get("schedule", []): walk_effects(e.get("then"), "event " + e["id"], True); walk_effects(e.get("else"), "event " + e["id"], True)
  reach = set(); ids_seen = set()
  for sid, sc in scenes.items():
      if sc.get("room") and sc["room"] not in rooms: err.append(f"{sid}: unknown room {sc['room']} (built-in rooms: {', '.join(sorted(ROOMS))}; or add engine/backgrounds/{sc['room']}/)")
      g = sc.get("gate")
      if g and g["type"] == "object" and g["object"] not in OBJECTS | ROOM_OBJ.get(sc.get("room"), set()): err.append(f"{sid}: unknown object {g['object']}")
      if g and g["type"] == "person" and g["who"] not in speakers: err.append(f"{sid}: unknown person {g['who']}")
      for l in sc.get("lines", []):
          if isinstance(l, list) and l[0] not in speakers | {"-", "$", "*", "YOU"}: warn.append(f"{sid}: speaker {l[0]} isn't in the cast (shown without a body)")
      walk_effects(sc.get("on_enter"), sid, True)
      for t in sc.get("tags_after", []):
          if t["tag"] not in CATALOG: err.append(f"{sid}: tag {t['tag']} not in catalog")
      player_refs({k: x for k, x in sc.items()}, sid, err)
      if sc.get("choices"):
          st = stuck_state(sc["choices"])
          if st == "too many states to check": warn.append(f"{sid}: too many states to check for a stuck balance")
          elif st is not None: err.append(f"{sid}: stuck when {json.dumps(st, ensure_ascii=False)}: every option shown costs more than the balance; add a free option shown when money is short")
      for c in sc.get("choices", []):
          if not c.get("id"): err.append(f"{sid}: a choice has no id")
          elif c["id"] in ids_seen: err.append(f"{sid}: duplicate option id {c['id']}")
          ids_seen.add(c.get("id"))
          if not c.get("evidence") and not sc.get("evidence_after"): warn.append(f"{sid}.{c.get('id')}: no evidence (not scored)")
          for ev in c.get("evidence", []):
              if ev["tag"] not in CATALOG: err.append(f"{sid}.{c['id']}: evidence tag {ev['tag']} not in catalog")
              if ev["score"] not in (-1, 0, 1): err.append(f"{sid}.{c['id']}: score must be -1, 0 or 1")
          for t in c.get("tags", []):
              if t["tag"] not in CATALOG: err.append(f"{sid}.{c['id']}: tag {t['tag']} not in catalog")
          walk_effects(c.get("effects"), f"{sid}.{c.get('id')}")
          for t in targets(c.get("next") or sc.get("next_after_choice")): reach.add(t)
      for t in targets(sc.get("next")): reach.add(t)
      if not sc.get("choices") and not sc.get("next") and not sc.get("ui"): err.append(f"{sid}: dead end (no choices, no next)")
  for t in reach:
      if t != "credits" and t not in scenes: err.append(f"link to missing scene {t}")
  start = p["meta"]["start_scene"]
  for sid in scenes:
      if sid != start and sid not in reach: warn.append(f"{sid}: no scene leads here")
  # analyze.py scores a player's tag note by its text, so one tag + note text must mean one score
  seen_notes = {}
  def notes(x):
      if isinstance(x, list):
          for y in x: notes(y)
      elif isinstance(x, dict):
          m = re.match(r"^\[([+-]?\d)\]\s*", x["note"]) if "tag" in x and isinstance(x.get("note"), str) else None
          if m:
              k = (x["tag"], x["note"][m.end():])
              if seen_notes.setdefault(k, m.group(1)) != m.group(1): err.append(f"tag {k[0]} note '{k[1]}' has two scores; reword one")
          for y in x.values(): notes(y)
  notes(p)
  fams = {}
  for sc in scenes.values():
      for c in sc.get("choices", []):
          for ev in c.get("evidence", []): fams.setdefault(ev["tag"], 0); fams[ev["tag"]] += 1
  print(f"{len(scenes)} scenes, {len(ids_seen)} options, {len(events)} scheduled events")
  print("tags with scored options:", ", ".join(f"{k}({v})" for k, v in sorted(fams.items())))
  for w in dict.fromkeys(warn): print("warn:", w)
  for e in err: print("ERROR:", e)
  return not err


if __name__ == "__main__":
  ok = True
  for n in sys.argv[1:] or sorted(glob.glob(os.path.join(packlib.STORIES, "*.json"))):
    print(f"== {os.path.basename(n)}"); ok = check(n) and ok
  sys.exit(0 if ok else 1)
