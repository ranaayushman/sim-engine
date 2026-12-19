"""The server can rebuild a run from the player's inputs alone, and ignores what the client claims.
usage: python3 engine/tests/test_replay.py   (needs node)"""
import glob, json, os, subprocess
ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORY, RUNTIME = os.path.join(ENGINE, "stories", "pehli_kamaai.json"), os.path.join(ENGINE, "core", "runtime.js")


def replay(events):
    out = subprocess.run(["node", os.path.join(ENGINE, "tools", "replay.js"), STORY, RUNTIME, "/dev/stdin"],
                         input=json.dumps({"events": events}), capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


runs = sorted(glob.glob(os.path.join(ENGINE, "reports", "verification", "runs", "pehli_kamaai", "*.json")))
assert runs, "no recorded pehli_kamaai runs"
for f in runs:  # every recorded browser run ends exactly where the game ended it
    d, r = json.load(open(f)), replay(json.load(open(f))["events"])
    # the avatar is telemetry the game doesn't send; validate.py keeps it to words, so state matches without it
    strip = lambda fl: {k: v for k, v in fl.items() if k not in ("looked", "avatar")}
    assert r["ok"], (f, r["problems"])
    assert (r["final"]["bal"], r["final"]["ending"], r["final"]["ledger"], strip(r["final"]["f"])) == \
           (d["bal"], d["ending"], d["ledger"], strip(d["f"])), f

ev = json.load(open(runs[0]))["events"]
forged = [dict(e, payload={**e["payload"], "balance_before": 10 ** 7}) if "balance_before" in (e.get("payload") or {}) else e for e in ev]
assert replay(forged)["final"]["bal"] == replay(ev)["final"]["bal"], "client balances must be ignored"

fake = [dict(e) for e in ev]
next(e for e in fake if e["event_type"] in ("option_chosen", "choice_committed"))["option_id"] = "made_up"
assert any("was not on screen" in p for p in replay(fake)["problems"]), "an option never shown must be flagged"
print("ok")
