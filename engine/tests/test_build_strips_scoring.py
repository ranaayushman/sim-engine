"""The player's build carries story and choices, never scoring rules; choices still report the whole state.
usage: python3 engine/tests/test_build_strips_scoring.py   (needs node)"""
import copy, json, os, re, subprocess, sys
ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ENGINE, "tools"))
import build, pack as packlib


def keys(x, out):
    if isinstance(x, list):
        for y in x: keys(y, out)
    elif isinstance(x, dict):
        out.update(x)
        for y in x.values(): keys(y, out)
    return out


def walk(x):
    if isinstance(x, list):
        for y in x: yield from walk(y)
    elif isinstance(x, dict):
        yield x
        for y in x.values(): yield from walk(y)


src = packlib.load("pehli_salary")
assert "evidence" in keys(src, set()), "anti: the source story must still hold its scoring"
player = copy.deepcopy(src); build.strip_scoring(player)
left = keys(player, set())
assert not {"evidence", "evidence_after"} & left, "scoring left in the player's copy"
ids = lambda p: [c["id"] for sc in p["scenes"].values() for c in sc.get("choices", [])]
assert ids(player) == ids(src), "stripping must not drop options"
SCORED = re.compile(r"^\[[+-]?\d\]")
note_list = lambda p: [x["note"] for x in walk(p) if "tag" in x and isinstance(x.get("note"), str)]
assert any(SCORED.match(n) for n in note_list(src)), "anti: the source story's notes must still carry their scores"
assert not [n for n in note_list(player) if SCORED.match(n)], "a tag note still shows its score"
assert len(note_list(player)) == len(note_list(src)) and all(note_list(player)), "stripping must keep every note's words"

for html in ("laptop_refund", "pehli_kamaai", "pehli_salary"):
    page = open(os.path.join(ENGINE, "builds", html + ".html")).read()
    story = json.loads(re.search(r"window\.STORY=(.*?);\n</script>", page, re.S).group(1))
    assert not {"evidence", "evidence_after"} & keys(story, set()), f"{html}.html still ships scoring (rebuild it)"
    assert not [n for n in note_list(story) if SCORED.match(n)], f"{html}.html still shows note scores (rebuild it)"

js = f"""
globalThis.window = {{STORY: {json.dumps(player)}}};
{open(os.path.join(ENGINE, "core", "runtime.js")).read()}
const S = window.GW.S; S.f.flat = "wagholi"; S.f.p_payslip = true; S.f.p_unseen = false;
const f = window.GW_RT.facts(Object.keys(window.STORY.scenes)[0], "x");
const ok = f.vars.flat === "wagholi" && f.vars.bal === S.bal && f.panels.includes("payslip") && !f.panels.includes("unseen") && !("p_payslip" in f.vars);
if (!ok) {{ console.error(JSON.stringify(f)); process.exit(1) }}
if (window.GW_RT.facts("no_such_scene", "x") !== null) {{ console.error("unknown scene must report nothing"); process.exit(1) }}
"""
subprocess.run(["node", "-e", js], check=True)
print("ok")
