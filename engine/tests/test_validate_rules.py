"""Validator rules: each pass case must validate, each anti case must be rejected.
usage: python3 engine/tests/test_validate_rules.py"""
import copy, contextlib, io, json, os, re, sys, tempfile
ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ENGINE, "tools"))
import validate

BASE = json.load(open(os.path.join(ENGINE, "stories", "laptop_refund.json")))


def valid(edit):
    story = copy.deepcopy(BASE); edit(story)
    with tempfile.NamedTemporaryFile("w", suffix=".json", dir=os.path.join(ENGINE, "stories"), delete=False) as f:
        json.dump(story, f)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return validate.check(f.name)
    finally:
        os.remove(f.name)


def choice(story, sid, oid):
    return next(c for c in story["scenes"][sid]["choices"] if c["id"] == oid)


def setk(obj, k, v): obj[k] = v


def one_score(s):
    for oid in ("din_mega", "din_one"): choice(s, "s8", oid)["tags"][0]["note"] = "[+1] dinner"


PASS = {
    "the same tag note text with the same score twice": one_score,
    "shipped story": lambda s: None,
    "free fallback shown below the cheapest price": lambda s: setk(choice(s, "s8", "din_skip"), "if", {"var": "bal", "lt": 40}),
    "free fallbacks for both panel states": lambda s: s["scenes"]["s8"]["choices"].extend([
        {"id": "din_skip_read", "text": "Skip", "if": {"seen": "menu_card"}},
        {"id": "din_skip_unread", "text": "Skip", "if": {"not": {"seen": "menu_card"}}}]),
    "free option always shown": lambda s: choice(s, "s8", "din_skip").pop("if"),
    "gendered wording in a line": lambda s: s["scenes"]["s8"]["lines"].append({"if": {"var": "avatar", "eq": "f"}, "say": [["-", "She checks the menu."]]}),
    "scheduled charge of the whole balance needs no on_fail": lambda s: s["schedule"][0].setdefault("then", []).append({"pay": {"var": "bal"}, "label": "all of it"}),
}


def two_scores(s):
    a, b = choice(s, "s8", "din_mega"), choice(s, "s8", "din_one")
    a["tags"][0]["note"] = "[-1] dinner"; b["tags"][0]["note"] = "[+1] dinner"


ANTI = {
    "one tag note text with two scores": two_scores,
    "free fallback that hides once a panel is opened": lambda s: setk(choice(s, "s8", "din_skip"), "if", {"not": {"seen": "menu_card"}}),
    "free fallback only after opening a panel": lambda s: setk(choice(s, "s8", "din_skip"), "if", {"seen": "menu_card"}),
    "no free option": lambda s: s["scenes"]["s8"].update(choices=[c for c in s["scenes"]["s8"]["choices"] if c["id"] != "din_skip"]),
    "free fallback leaves a gap (shown under 30, chai costs 40)": lambda s: setk(choice(s, "s8", "din_skip"), "if", {"var": "bal", "lt": 30}),
    "free fallback that never shows": lambda s: setk(choice(s, "s8", "din_skip"), "if", {"var": "bal", "lt": 0}),
    "free fallback behind an unrelated flag": lambda s: setk(choice(s, "s8", "din_skip"), "if", "trial"),
    "option shown by avatar": lambda s: setk(choice(s, "s8", "din_one"), "if", {"var": "avatar", "eq": "m"}),
    "evidence scored by gender": lambda s: choice(s, "s8", "din_one")["evidence"][0].update({"if": {"not": {"var": "gender", "eq": "f"}}}),
    "route chosen by avatar": lambda s: s["scenes"]["s8"].update(next_after_choice=[{"if": "avatar", "go": "s9"}, {"go": "s9"}]),
    "price set by avatar": lambda s: setk(choice(s, "s8", "din_one"), "cost", {"var": "avatar"}),
    "scheduled charge of a fixed amount with no on_fail": lambda s: s["schedule"][0].setdefault("then", []).append({"pay": 500, "label": "fee"}),
}

bad = [n for n, f in PASS.items() if not valid(f)] + [n for n, f in ANTI.items() if valid(f)]
for story in ("laptop_refund", "pehli_kamaai", "pehli_salary"):
    with contextlib.redirect_stdout(io.StringIO()):
        if not validate.check(story): bad.append(f"{story} as shipped")

# the tag list must match AlphaEngine's, when its repo sits next to this one
traits = os.path.join(ENGINE, "..", "..", "alpha-engine", "alpha_engine", "content", "data", "traits.yaml")
if os.path.isfile(traits):
    engine_tags = set(re.findall(r"^  ([A-Z]{2}\.[a-z_]+):", open(traits).read(), re.M))
    if engine_tags != validate.CATALOG: bad.append(f"tag list differs from AlphaEngine: {sorted(engine_tags ^ validate.CATALOG)}")
else:
    print("skip: alpha-engine repo not found, tag list not compared")

assert not bad, "wrong verdict: " + "; ".join(bad)
print(f"ok ({len(PASS)} pass, {len(ANTI)} anti)")
