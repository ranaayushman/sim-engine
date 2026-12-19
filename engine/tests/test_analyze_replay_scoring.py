"""analyze.py's backend and AlphaEngine columns score through the server's replay: one panel opened counts
one panel's rule, and a run the server would refuse scores nothing.
usage: ../alphape-backend-master/.venv/bin/python engine/tests/test_analyze_replay_scoring.py   (needs pandas, alpha_engine, node)"""
import copy, glob, json, os, sys
ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ENGINE, "tools"), os.path.join(ENGINE, "tools", "verify")]
try:
    import analyze as A
except ImportError as e:
    print(f"skip: {e}"); sys.exit(0)

p = json.load(open(os.path.join(ENGINE, "stories", "laptop_refund.json")))
files = A.replay_files("laptop_refund")
run = None
for f in sorted(glob.glob(os.path.join(A.REPORTS, "runs", "laptop_refund", "*.json"))):
    ev = A.normalize(json.load(open(f)))["events"]
    opened = {e["payload"].get("panel") for e in ev if e["event_type"] == "panel_opened" and e["scene_id"] == "s7"}
    if opened == {"history"}: run = ev; break
if run is None:
    print("skip: no recorded run opens only the history panel at s7"); sys.exit(0)

be, al, problems = A.score_server(p, run, files, "t1")
assert not problems, problems
A_tags = A.tags_to_traits; A.tags_to_traits = lambda t: t
spec = A.score_spec(p, run); A.tags_to_traits = A_tags
assert be["tags"]["VE.terms"]["net"] == spec["VE.terms"][0], "opening history must not credit the EMI-terms rule"
# chance = shown and condition held: the EMI-terms rule at s7 never held, so only s3 counts
assert be["tags"]["VE.terms"]["chances"] == spec["VE.terms"][1] - 1
assert {k: (v["net"], v["chances"]) for k, v in be["traits"].items()} == {k: (v["net"], v["chances"]) for k, v in al["traits"].items()}

bad = copy.deepcopy(run)
pick = next(e for e in bad if e["event_type"] in ("choice_committed", "option_chosen") and e["scene_id"] == "s7")
pick["option_id"] = "no_such_option"
be, al, problems = A.score_server(p, bad, files, "t2")
assert problems and not be["tags"] and not al["tags"], "anti: a run the server refuses must score nothing"
print("ok")
