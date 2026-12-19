#!/usr/bin/env node
/* Server-side replay: rebuild a run's state from what the player did, with the same runtime.js the
   game runs. The client's balances, tags and scores are never read, only its inputs:
   panels opened and the option committed in each scene (and the avatar, if an avatar_chosen event is there;
   the game doesn't send it, and validate.py keeps the avatar to words only).

   usage: node replay.js <story.json> <runtime.js> <run.json>     (run.json: {"events": [...]})
   It also decides, on the server, whether each scoring rule's condition held: for every option on screen
   it applies that option to a copy of the state (as if the player had picked it) and tests the option's
   rules there. A rule on an option the player could not afford never holds.

   prints JSON: {ok, problems, choices:[{scene, option, visible, bal, options:{id:{affordable, rules:[{tag, score, held, kind}]}}}],  kind: choice | process (panels) | money (state)
                 settled:[{id, status, rules:[{tag, score}]}], final:{bal, f, node, ledger, ending}} */
const fs = require("fs"), vm = require("vm");

function replay(story, runtimeSrc, events) {
  const window = { STORY: story };
  const hooks = [];
  let quiet = false;
  window.GW_HOOK = (k, d) => { if (!quiet) hooks.push([k, d]) };
  const ctx = { window, localStorage: { getItem: () => null, setItem() {}, removeItem() {} }, console, crypto: {} };
  vm.runInNewContext(runtimeSrc, ctx);
  const G = window.GW, N = window.GW_N, RT = window.GW_RT, S = G.S;

  const ev = [...events].sort((a, b) => a.client_seq - b.client_seq);
  const avatar = ev.find((e) => e.event_type === "avatar_chosen");
  if (avatar) S.f.avatar = (avatar.payload || {}).avatar;
  const picks = ev.filter((e) => e.event_type === "option_chosen" || e.event_type === "choice_committed")
    .map((e) => [e.scene_id, e.option_id]);
  const panels = {};
  for (const e of ev) if (e.event_type === "panel_opened")
    (panels[e.scene_id] = panels[e.scene_id] || []).push((e.payload || {}).panel_id || (e.payload || {}).panel);

  const outcome = {};  // "obligation|status" -> its rules, from every effect list in the story
  const walk = (effs) => (effs || []).forEach((e) => {
    if (e.settle) outcome[`${e.settle}|${e.status || "settled"}`] = (e.evidence || []).map((r) => ({ tag: r.tag, score: r.score }));
    ["then", "else", "on_ok", "on_fail"].forEach((k) => walk(e[k]));
  });
  (story.schedule || []).forEach((e) => { walk(e.then); walk(e.else) });
  for (const sc of Object.values(story.scenes)) { walk(sc.on_enter); (sc.choices || []).forEach((c) => walk(c.effects)) }

  // one visible option applied to a copy of the state; S is restored in place because runtime.js closes over it
  const whatIf = (sc, c) => {
    const saved = JSON.stringify(S); quiet = true;
    try {
      const cost = c.cost ? c.cost() : 0;
      if (cost > 0 && !G.pay(cost, RT.text(c.why), c.cat)) return { affordable: false, rules: [] };
      c.do(S);
      const raw = sc.choices.find((x) => x.id === c.id);
      return { affordable: true, rules: (raw.evidence || []).concat(sc.evidence_after || [])
        .map((r) => ({ tag: r.tag, score: r.score, held: RT.test(r.if), kind: !r.if ? "choice" : /"var"/.test(JSON.stringify(r.if)) ? "money" : "process" })) };
    } finally { const o = JSON.parse(saved); for (const k of Object.keys(S)) delete S[k]; Object.assign(S, o); quiet = false }
  };

  const out = { ok: true, problems: [], choices: [], settled: [] };
  let id = S.node, steps = 0, k = 0;
  while (id && id !== "credits" && steps++ < 10000) {
    const n = N[id];
    if (!n) { out.problems.push(`missing scene ${id}`); break; }
    S.node = id;
    if (n.at) G.advance(n.at[0], n.at[1], n.at[2]);
    if (n.enter) n.enter(S);
    if (n.lines) n.lines();
    if (n.choices) {
      if (k >= picks.length) { out.stopped = { scene: id, visible: n.choices.filter((c) => !c.if || c.if()).map((c) => c.id) }; break; }
      const [sid, oid] = picks[k++];
      if (sid !== id) { out.problems.push(`pick ${k} is for ${sid}, replay is at ${id}`); break; }
      for (const p of panels[id] || []) S.f["p_" + p] = true;
      const visible = n.choices.filter((c) => !c.if || c.if()).map((c) => c.id);
      const c = n.choices.find((x) => x.id === oid);
      if (!c || !visible.includes(oid)) { out.problems.push(`${id}.${oid} was not on screen (shown: ${visible})`); break; }
      const options = Object.fromEntries(n.choices.filter((x) => visible.includes(x.id)).map((x) => [x.id, whatIf(story.scenes[id], x)]));
      const cost = c.cost ? c.cost() : 0;
      if (cost > 0 && !G.pay(cost, RT.text(c.why), c.cat)) { out.problems.push(`${id}.${oid} costs ${cost}, balance ${S.bal}`); break; }
      c.do(S);
      out.choices.push({ scene: id, day: S.d, option: oid, visible, bal: S.bal, options });
      id = c.go();
    } else id = n.next ? n.next() : null;
  }
  if (k < picks.length) out.problems.push(`${picks.length - k} picks not replayed`);
  out.settled = hooks.filter(([h]) => h === "settle").map(([, d]) => ({ ...d, rules: outcome[`${d.id}|${d.status}`] || [] }));
  const ending = (RT.P.endings || []).find((e) => RT.test(e.if));
  out.final = { bal: S.bal, f: S.f, node: id, ledger: S.ledger, ending: ending && ending.id };
  out.ok = !out.problems.length;
  return out;
}

module.exports = { replay };
if (require.main === module) {
  const [story, runtime, run] = process.argv.slice(2);
  const r = replay(JSON.parse(fs.readFileSync(story, "utf8")), fs.readFileSync(runtime, "utf8"),
                   JSON.parse(fs.readFileSync(run, "utf8")).events);
  process.stdout.write(JSON.stringify(r));
}
