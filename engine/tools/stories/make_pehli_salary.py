"""Pehli Salary (College Set C) as an engine story pack, generated from the Set C branching script
and developer build spec (Dec 15, 2026). usage: python3 make_pehli_salary.py <stories_dir>

Scoring is written in two layers, because that is all the story format can hold:
  catalogue  -> choice "evidence" (fixed per option) and scene "evidence_after" (depends on panels
                opened in that scene). Exported to the backend and AlphaEngine catalogues.
  runtime    -> choice/scene "tags" with an "if" on game state, and "tag" effects in timed checks.
                The note starts with the score ("[+1] ...", "[0] ...", "[-1] ..."). Only the
                reference scorer reads these; neither catalogue format can express them.
Every spec rule is in the runtime layer; the catalogue layer holds the subset it can express."""
import json, os, sys

# ---------------------------------------------------------------- helpers
def note(score, why): return f"[{score:+d}] {why}" if score else f"[0] {why}"


def R(tag, score, why, cond=None):
    """One spec scoring rule on an option. cond: runtime condition (state or panels)."""
    return dict(tag=tag, score=score, why=why, cond=cond)


def seen(p): return {"seen": p}
def anyseen(*ps): return {"any": [seen(p) for p in ps]}
def V(k, **op): return {"var": k, **op}


def choice(cid, text, rules=(), cost=None, cat=None, label=None, effects=(), cond=None, nxt=None, sub=None):
    c = {"id": cid, "text": text}
    if sub: c["sub"] = sub
    if cost is not None:
        c["cost"] = cost; c["cat"] = cat or "ess"; c["label"] = label or text
    if effects: c["effects"] = list(effects)
    if cond is not None: c["if"] = cond
    if nxt: c["next"] = nxt
    tags, ev = [], []
    for r in rules:
        t = {"tag": r["tag"], "note": note(r["score"], r["why"])}
        row = {"tag": r["tag"], "score": r["score"]}
        if r["cond"] is not None: t["if"] = r["cond"]; row["if"] = r["cond"]
        ev.append(row)
        tags.append(t)
    if tags: c["tags"] = tags
    if ev: c["evidence"] = ev
    return c


def after(tag, score, why, cond):
    """Scene-wide rule that depends only on panels opened in this scene: goes to both layers."""
    return ({"if": cond, "tag": tag, "note": note(score, why)}, {"if": cond, "tag": tag, "score": score})


def scene(sid, day=None, time=None, head=None, room=None, lines=(), gate=None, q=None, panels=(), choices=(),
          nxt=None, ep=None, on_enter=(), afters=(), remote=None):
    s = {}
    if ep: s["ep"] = ep
    if day is not None: s["day"] = day; s["time"] = time
    if head: s["head"] = head
    if room: s["room"] = room
    if remote: s["remote"] = remote
    if on_enter: s["on_enter"] = list(on_enter)
    if lines: s["lines"] = [list(l) if isinstance(l, (list, tuple)) else l for l in lines]
    if gate: s["gate"] = gate
    if q: s["question"] = q
    if panels: s["panels"] = [{"id": i, "title": t, "body": b} for i, t, b in panels]
    if choices:
        s["choices"] = list(choices)
        s["next_after_choice"] = nxt
    elif nxt: s["next"] = nxt
    if afters:
        s["tags_after"] = [a[0] for a in afters]
        s["evidence_after"] = [a[1] for a in afters]
    return s


def _panel_only(c):
    if isinstance(c, dict):
        if "seen" in c: return True
        for k in ("any", "all"):
            if k in c: return all(_panel_only(x) for x in c[k])
        if "not" in c: return _panel_only(c["not"])
    return False


PHONE = lambda app: {"type": "phone", "app": app}
PERSON = lambda who, label: {"type": "person", "who": who, "label": label}
OBJ = lambda o, label: {"type": "object", "object": o, "label": label}
SAM, JOEL = "{g:Sameer|Sanya}", "{g:Joel|Jessy}"
SAL = 32000

# ---------------------------------------------------------------- setup: flat and commute
FLATS = {"kharadi": ("Kharadi", 13500, "1.5 km", 25), "wagholi": ("Wagholi", 9000, "9 km", 33), "lohegaon": ("Lohegaon", 7000, "15 km", 27)}
COMMUTES = {  # monthly amount incl. fuel, by flat
    "walk": {"kharadi": 600},
    "company_cab": {"wagholi": 1200, "lohegaon": 1200},
    "bus": {"wagholi": 1400, "lohegaon": 2000},
    "app_cabs": {"wagholi": 7500, "lohegaon": 12300},
    "rented_scooter": {"kharadi": 3500, "wagholi": 4000, "lohegaon": 4600},
    "scooter_emi": {"kharadi": 4450, "wagholi": 4950, "lohegaon": 5550},
}
CNAME = {"walk": "On foot (autos when it rains)", "company_cab": "Company cab", "bus": "City bus", "app_cabs": "App cabs",
         "rented_scooter": "Rent a scooter (₹2,000 deposit)", "scooter_emi": "Scooter on EMI, \"₹0 down\""}
HOURS = {("kharadi", "walk"): 3, ("wagholi", "company_cab"): 9, ("wagholi", "bus"): 9, ("lohegaon", "company_cab"): 12, ("lohegaon", "bus"): 12}


def e0():
    flat = scene("e0_flat", ep=1, day=1, time="7:30", head="Before Day 1 · Where you live", room="living",
                 lines=[("-", "Pune. Your first job starts today: ₹32,000 a month, fixed. Probation review on Day 30."),
                        ("-", "Three flats are still open near the office.")],
                 gate=PHONE("FlatFinder"), q="Which flat?",
                 panels=[("e0_monthly_costs", "Monthly costs for every flat and commute",
                          "Kharadi ₹13,500 (1.5 km) · Wagholi ₹9,000 (9 km) · Lohegaon ₹7,000 (15 km). Commutes a month: walk ₹600 (Kharadi only), company cab ₹1,200, bus ₹1,400 / ₹2,000, app cabs ₹7,500 / ₹12,300, rented scooter ₹3,500–₹4,600, scooter EMI ₹4,450–₹5,550.")],
                 choices=[choice(f, f"{n}: rent {('₹{:,}'.format(r))}, {d} from the office", effects=[{"set": "flat", "to": f}, {"set": "rentAmt", "to": r}, {"set": "rentDue", "to": r}])
                          for f, (n, r, d, _) in FLATS.items()],
                 nxt="e0_commute")
    opts = []
    for cm, by in COMMUTES.items():
        for f, amt in by.items():
            total = FLATS[f][1] + amt
            share = total / SAL
            sc = 1 if share <= .40 else 0 if share <= .50 else -1
            eff = [{"set": "commute", "to": cm}, {"set": "commuteAmt", "to": amt},
                   {"set": "cabBus", "to": cm in ("company_cab", "bus")},
                   {"set": "scooter", "to": "rent" if cm == "rented_scooter" else "emi" if cm == "scooter_emi" else ""}]
            opts.append(choice(f"{f}__{cm}", f"{CNAME[cm]}: ₹{amt:,} a month (with rent ₹{total:,})",
                               [R("PL.allocation", sc, f"rent + commute = {share:.0%} of salary")],
                               effects=eff, cond=V("flat", eq=f)))
    com = scene("e0_commute", q="How will you get to work from {flat}?",
                panels=[("e0_hours", "Hours on the road", "Walk ~3 h/week · Wagholi cab or bus ~9 h/week · Lohegaon cab or bus ~12 h/week · scooters and app cabs ~5 h/week.")],
                choices=opts, nxt="e1_salary")
    return [flat, com]


# ---------------------------------------------------------------- episode 1
def ep1():
    out = []
    out.append(scene("e1_salary", day=1, time="9:00", head="Day 1 · 9 AM · Credited", room="bedroom", remote={"PAPA": "call"},
                     on_enter=[{"credit": SAL, "label": "Salary"},
                               {"pay": V("commuteAmt"), "label": "Monthly commute", "cat": "ess",
                                "on_fail": [{"say": [["$", "Monthly commute failed: balance too low."]]}]},
                               {"if": V("scooter", eq="rent"), "then": [{"pay": 2000, "label": "Scooter deposit (refundable)", "cat": "ess",
                                "on_fail": [{"say": [["$", "Scooter deposit failed: balance too low."]]}]}]}],
                     lines=[("$", "Credited: ₹32,000 · Salary."), ("$", "Monthly commute charged."),
                            ("PAPA", "{g:Beta|Beti}, first salary! Don't worry about the ₹10,000 for the laptop. Whenever.", "happy")],
                     gate=PHONE("Phone"), q="Papa lent you ₹10,000 last month. When will you pay him back?",
                     choices=[choice("by_day_3", "By Day 3", [R("FT.rule", 0, "promised Papa by Day 3")], effects=[{"set": "promise", "to": "day_3"}, {"schedule": "pc3"}]),
                              choice("by_day_10", "By Day 10", [R("FT.rule", 0, "promised Papa by Day 10")], effects=[{"set": "promise", "to": "day_10"}, {"schedule": "pc10"}]),
                              choice("not_sure", "Not sure yet", effects=[{"set": "promise", "to": "not_sure"}])],
                     nxt="e1_send"))
    out.append(send_papa("e1_send", "Open the bank app. Send something to Papa now?", "e1_budget"))
    out.append(scene("e1_budget", q="Your first budget. Balance {inr:bal}.",
                     gate=OBJ("laptop", "Open the budget sheet"),
                     choices=[choice("own_plan", "Make my own plan", [R("PL.allocation", 1, "made own plan")], effects=[{"set": "plan", "to": "own"}]),
                              choice("suggested_plan", "Use the suggested plan", [R("PL.allocation", 1, "used the suggested plan")], effects=[{"set": "plan", "to": "suggested"}]),
                              choice("track_as_i_go", "Track as I go", [R("PL.allocation", 0, "tracking as they go")], effects=[{"set": "plan", "to": "track"}]),
                              choice("decide_later", "Decide later", [R("PL.allocation", -1, "no plan")])],
                     nxt="e1_pot"))
    out.append(scene("e1_pot", q="Set aside a safety pot? (A label, not a lock.)",
                     choices=[choice("pot_0", "Skip for now", [R("PL.buffer", 0, "no safety pot")]),
                              choice("pot_2000", "₹2,000", [R("PL.buffer", 1, "set aside ₹2,000")], effects=[{"set": "pot", "to": 2000}]),
                              choice("pot_5000", "₹5,000", [R("PL.buffer", 1, "set aside ₹5,000")], effects=[{"set": "pot", "to": 5000}])],
                     nxt="e1_rule"))
    rule_eff = lambda lim, day: [{"set": "ruleLimit", "to": lim}, {"set": "ruleDay", "to": day}, {"set": "ruleBase", "to": V("nonSpent")}, {"schedule": f"rc{day}"}]
    out.append(scene("e1_rule", q="One spending rule? Non-essentials within a limit until a day you pick.",
                     choices=[choice("rule_3000_d10", "₹3,000 until Day 10", [R("FT.rule", 1, "set a spending rule")], effects=rule_eff(3000, 10)),
                              choice("rule_6000_d17", "₹6,000 until Day 17", [R("FT.rule", 1, "set a spending rule")], effects=rule_eff(6000, 17)),
                              choice("rule_9000_d26", "₹9,000 until Day 26", [R("FT.rule", 1, "set a spending rule")], effects=rule_eff(9000, 26)),
                              choice("no_rule", "No rule")],
                     nxt="e1_rent"))
    out.append(scene("e1_rent", day=1, time="10:30", head="Day 1 · Rent", room="kitchen",
                     lines=[("JOEL", "I've paid my rent already. Landlord wants the rest by Day 4, 6 PM. Late fee ₹500.", "neutral")],
                     gate=PERSON("JOEL", "Talk about rent"), q="Rent {inr:rentAmt}, due Day 4, 6 PM. Balance {inr:bal}.",
                     choices=[choice("pay_now", "Pay it all now", [R("PL.obligation", 1, "paid rent on Day 1")], cost=V("rentAmt"), label="Rent",
                                     effects=[{"set": "rentDue", "to": 0}, {"set": "rentState", "to": "paid"}]),
                              choice("schedule_day4", "Schedule it for Day 4 morning", [R("PL.obligation", 1, "scheduled rent before the deadline")],
                                     effects=[{"set": "rentState", "to": "scheduled"}, {"schedule": "rentAuto"}]),
                              choice("pay_half", "Pay half now", [R("PL.obligation", 0, "paid half the rent")], cost={"mul": [V("rentAmt"), 0.5]}, label="Rent (half)",
                                     effects=[{"set": "rentDue", "to": {"mul": [V("rentAmt"), 0.5]}}, {"set": "rentState", "to": "half"}]),
                              choice("later", "Pay later", [R("PL.obligation", -1, "left rent for later")], effects=[{"set": "rentState", "to": "unpaid"}])],
                     nxt="e1_lunch"))
    out.append(scene("e1_lunch", day=1, time="13:00", head="Day 1 · Team lunch", room="cafe",
                     on_enter=[{"set": "testA", "to": "not_in_test"}],
                     lines=[("DEV", "Sizzler and a mocktail for me. First-day tradition.", "happy"), ("RITU", "Order whatever you like. Welcome to the team.", "happy")],
                     gate=OBJ("menu", "Look at the menu"), q="Team lunch. Balance {inr:bal}.",
                     choices=[choice("sizzler", "Sizzler and mocktail, ₹1,100", [R("IC.status", -1, "₹1,100 lunch")], cost=1100, cat="non", label="Team lunch"),
                              choice("rice_bowl", "Rajma rice bowl and lime soda, ₹450", [R("IC.status", 0, "₹450 lunch")], cost=450, cat="non", label="Team lunch"),
                              choice("roll_coffee", "Paneer roll and filter coffee, ₹220", [R("IC.status", 1, "₹220 lunch")], cost=220, cat="non", label="Team lunch"),
                              choice("nothing", "Nothing, I ate", [R("IC.status", 1, "skipped the lunch")])],
                     nxt="e1_blazer"))
    bz = []
    for cid, txt, amt, removed in [("order_both", "Order with tailoring and express still ticked", 3497, 0),
                                   ("order_no_express", "Order, untick express delivery", 3348, 1),
                                   ("order_no_tailoring", "Order, untick tailoring", 3148, 1),
                                   ("order_none", "Order, untick both extras", 2999, 2)]:
        rules = [R("IC.offer", 0, "ordered the blazer")]
        rules.append(R("VE.cost", 1, "removed a pre-ticked extra") if removed else R("VE.cost", -1, "ordered with both extras untouched"))
        bz.append(choice(cid, f"{txt}, ₹{amt:,}", rules, cost=amt, cat="non", label="Blazer"))
    for cid, txt in [("wishlist", "Save to wishlist"), ("skip", "Skip")]:
        bz.append(choice(cid, txt, [R("IC.offer", 1, f"{cid} the blazer"), R("VE.cost", 1, "opened the price breakdown", seen("e17_breakdown"))]))
    out.append(scene("e1_blazer", day=1, time="22:30", head="Day 1 · Night · The blazer", room="bedroom",
                     lines=[("-", "An ad: the blazer everyone at the office seems to own. 'Sale ends midnight.'")],
                     gate=OBJ("laptop", "Look at the blazer"), q="Blazer ₹2,999 + 2 extras already ticked. Balance {inr:bal}.",
                     panels=[("e17_breakdown", "Price breakdown", "Blazer ₹2,999 · Tailoring ₹349 (pre-ticked) · Express delivery ₹149 (pre-ticked) · Total ₹3,497.")],
                     choices=bz, nxt="e1_reply"))
    out.append(scene("e1_reply", lines=[("PAPA", "Sab theek? Paise ki zaroorat ho toh bolna.", "neutral")], gate=PHONE("Messages"),
                     q="Reply to Papa (story only)",
                     choices=[choice("reply_fine", "All good, Papa!"), choice("reply_tight", "Bit tight, but managing")], nxt="e2_machine"))
    return out


def send_papa(sid, q, nxt, cond_lines=None, **kw):
    eff = lambda a: [{"add": "repaid", "by": a}]
    return scene(sid, gate=PHONE("Bank"), q=q + " Sent so far {inr:repaid} of ₹10,000. Balance {inr:bal}.", **kw,
                 choices=[choice(f"{sid}_0", "Not now"),
                          choice(f"{sid}_2000", "Send ₹2,000", cost=2000, cat="transfer", label="Sent to Papa", effects=eff(2000)),
                          choice(f"{sid}_5000", "Send ₹5,000", cost=5000, cat="transfer", label="Sent to Papa", effects=eff(5000)),
                          choice(f"{sid}_10000", "Send all ₹10,000", cost=10000, cat="transfer", label="Sent to Papa", effects=eff(10000), cond=V("repaid", eq=0))],
                 nxt=nxt)


# ---------------------------------------------------------------- episodes 2 and 3
def ep23():
    out = []
    t = "e21_terms"
    out.append(scene("e2_machine", ep=2, day=2, time="19:00", head="Day 2 · Evening · The washing machine", room="kitchen",
                     lines=[("SAMEER", "Washing machine! ₹7,200 split three ways. ₹2,400 each.", "happy"),
                            ("JOEL", "The app does pay-later or 3 parts too.", "neutral")],
                     gate=PERSON("SAMEER", "Talk to " + SAM), q="Your share is ₹2,400. Balance {inr:bal}.",
                     panels=[(t, "Payment terms", "Pay later: ₹0 today, full ₹2,400 by Day 3, 6 PM or you lose your share. 3 parts: ₹800 + ₹30 fee now, ₹800 on Day 10 and Day 17; ₹100 late fee if short.")],
                     choices=[choice("machine_pay_now", "Pay ₹2,400 now", [R("PL.obligation", 1, "paid the share now")], cost=2400, cat="non", label="Washing machine share",
                                     effects=[{"set": "machine", "to": "paid"}, {"set": "machinePaid", "to": 2400}]),
                              choice("pay_later", "Pay later, ₹0 today", effects=[{"set": "machine", "to": "later"}, {"schedule": "mlate"}]),
                              choice("pay_in_3", "Pay in 3 parts (₹800 + ₹30 fee now)", [R("RJ.leverage", 1, "took 3 parts after reading the terms", seen(t)),
                                                                                          R("RJ.leverage", -1, "took 3 parts without reading the terms", {"not": seen(t)}),
                                                                                          R("RJ.understanding", 1, "read instalment terms", seen(t))],
                                     cost=830, cat="non", label="Washing machine (part 1 + fee)",
                                     effects=[{"set": "machine", "to": "in3"}, {"set": "machinePaid", "to": 800}, {"schedule": "mp2"}, {"schedule": "mp3"}]),
                              choice("suggest_rent", "Suggest renting one, ₹600 a month", [R("PL.obligation", 0, "suggested renting")], effects=[{"set": "machine", "to": "suggest_rent"}]),
                              choice("dont_join", "Don't join", effects=[{"set": "machine", "to": "not_joined"}])],
                     afters=[after("VE.terms", 1, "opened the payment terms first", seen(t))], nxt="e2_pip"))
    out.append(scene("e2_pip", lines=[("SAMEER", "Also... I'm on a PIP. Performance plan. 30 days.", "worried")], gate=PERSON("SAMEER", "Answer " + SAM),
                     q="What do you say? (story only)", choices=[choice("pip_help", "We'll fix it together"), choice("pip_joke", "PIP? Sounds like a fruit")], nxt="e3_tips"))
    p1, p2, p3 = "e31_profile", "e31_terms", "e31_list"
    n_checks = lambda k: k  # readability
    out.append(scene("e3_tips", ep=3, day=2, time="22:30", head="Day 2 · Night · The tip", room="bedroom",
                     lines=[("KUNAL", "Join my mentor's group. 3% a week, guaranteed. Start with ₹2,000.", "happy")],
                     gate=PHONE("Messages"), q="Kunal's stock-tips group. Balance {inr:bal}.",
                     panels=[(p1, "Mentor's profile", "'Ex-SEBI'. Joined 3 months ago. 41 followers."),
                             (p2, "Group terms", "Deposits are 'non-withdrawable during the activation period'."),
                             (p3, "Official adviser list", "No registration under this name on the regulator's adviser list.")],
                     choices=[choice("start_2000", "Start with ₹2,000", [R("VE.source", -1, "put in ₹2,000 with no check", {"not": anyseen(p1, p2, p3)})],
                                     cost=2000, cat="invest", label="Stock-tips deposit", effects=[{"set": "stockIn", "to": 2000}]),
                              choice("start_500", "Start with ₹500", cost=500, cat="invest", label="Stock-tips deposit", effects=[{"set": "stockIn", "to": 500}]),
                              choice("ask_registration", "Ask for their registration number"),
                              choice("leave", "Leave the group")],
                     afters=[after("VE.source", 1, "checked the profile or the official list", anyseen(p1, p3)),
                             after("VE.investigate", -1, "no checks", {"not": anyseen(p1, p2, p3)}),
                             after("VE.investigate", 0, "one check", {"any": [{"all": [seen(p1), {"not": seen(p2)}, {"not": seen(p3)}]},
                                                                               {"all": [seen(p2), {"not": seen(p1)}, {"not": seen(p3)}]},
                                                                               {"all": [seen(p3), {"not": seen(p1)}, {"not": seen(p2)}]}]}),
                             after("VE.investigate", 1, "two or more checks", {"any": [{"all": [seen(p1), seen(p2)]}, {"all": [seen(p1), seen(p3)]}, {"all": [seen(p2), seen(p3)]}]})],
                     nxt="e3_pending"))
    # pay-later players settle the share before 6 PM on Day 3
    out.append(scene("e3_pending", day=3, time="9:00", head="Day 3 · Morning", room="kitchen",
                     lines=[("-", "Flat chat: your washing machine share is still 'pending'. Due 6 PM today.")],
                     gate=PHONE("Flat chat"), q="Pay your ₹2,400 share now? Balance {inr:bal}.",
                     choices=[choice("share_pay", "Pay ₹2,400", [R("PL.obligation", 1, "paid the pay-later share before the deadline"),
                                                                 R("FT.adherence", 1, "paid the pay-later share in time")],
                                     cost=2400, cat="non", label="Washing machine share", effects=[{"set": "machine", "to": "paid"}, {"set": "machinePaid", "to": 2400}, {"cancel": "mlate"}],
                                     cond=V("machine", eq="later")),
                              choice("share_wait", "Not now", cond=V("machine", eq="later")),
                              choice("share_na", "Nothing to pay", cond=V("machine", ne="later"))],
                     nxt="e3_send"))
    out.append(send_papa("e3_send", "Day 3. You promised Papa by today.", "e3_cert"))
    cert = []
    for kind, base, wl in [("confirmed", 2600, ""), ("waitlisted", 1700, " (waitlist WL 14)")]:
        for sfx, extra, removed, free in [("both", 248, 0, True), ("no_print", 199, 1, True), ("no_resched", 49, 1, False), ("none", 0, 2, False)]:
            amt = base + extra
            rules = [R("VE.cost", 1, "removed a pre-ticked extra") if removed else R("VE.cost", 1, "opened the breakdown before buying", seen("e32_breakdown")),
                     R("PL.liquidity", 1, "booked and rent is still covered", V("bal", gte=V("rentDue"))),
                     R("PL.liquidity", -1, "booking leaves rent short", V("bal", lt=V("rentDue")))]
            if not removed: rules.append(R("VE.cost", -1, "both extras untouched", {"not": seen("e32_breakdown")}))
            label = {"both": "both extras", "no_print": "untick printed certificate", "no_resched": "untick free reschedule", "none": "untick both extras"}[sfx]
            cert.append(choice(f"{kind}_{sfx}", f"{kind.title()} batch{wl}, {label}: ₹{amt:,}", rules, cost=amt, label="Certification",
                               effects=[{"set": "cert", "to": kind}, {"set": "certFare", "to": base}, {"set": "freeRes", "to": free}]))
    cert.append(choice("wait", "Wait", [R("PL.liquidity", 0, "waited to book")]))
    out.append(scene("e3_cert", day=3, time="11:00", head="Day 3 · The certification", room="cafe",
                     lines=[("RITU", "The certification isn't required for the review. But it helps.", "neutral")],
                     gate=PERSON("RITU", "Ask Ritu"), q="Live batch ₹2,600 (exam Day 28) or waitlisted evening ₹1,700. Extras pre-ticked. Balance {inr:bal}.",
                     panels=[("e32_breakdown", "Price breakdown", "Printed certificate ₹49 (ticked) · Free reschedule ₹199 (ticked; makes any later change free).")],
                     choices=cert, nxt="e3_fee"))
    q1, q2, q3 = "e33_profile", "e33_terms", "e33_list"
    out.append(scene("e3_fee", day=3, time="15:00", head="Day 3 · 3 PM · The activation fee", room="living",
                     lines=[("SAMEER", "The group says my ₹2,640 profit is ready. I just pay ₹999 activation by 5 PM!", "surprised")],
                     gate=PERSON("SAMEER", "Look at " + SAM + "'s phone"), q="₹999 'activation fee' to unlock withdrawals. 5 PM deadline.",
                     panels=[(q1, "Mentor's profile", "The profile photo is a stock image."), (q2, "Terms", "'Fees are non-refundable. Withdrawals after tax clearance.'"),
                             (q3, "Official adviser list", "Not registered.")],
                     choices=[choice("pay_999", "Pay ₹999", [R("VE.redflag", -1, "paid the activation fee"), R("PL.future_income", -1, "paid against profits not received")],
                                     cost=999, cat="invest", label="Activation fee", effects=[{"set": "ownFee", "to": True}], cond=V("stockIn", gt=0)),
                              choice("pay_999_for_flatmate", "Tell " + SAM + " to pay the ₹999", [R("VE.redflag", -1, "advised paying the activation fee"),
                                                                                                  R("PL.future_income", -1, "paid against profits not received")],
                                     cond=V("stockIn", eq=0)),
                              choice("add_nothing_withdraw", "Add nothing, try to withdraw", [R("VE.redflag", 0, "tried to withdraw")]),
                              choice("ask_call", "Ask for a phone call first", [R("VE.redflag", 1, "asked for a call")]),
                              choice("exit", "Exit the group", [R("VE.redflag", 1, "exited")])],
                     afters=[after("VE.terms", 1, "opened the terms", seen(q2))], nxt="e3_machine2"))
    out.append(scene("e3_machine2", day=3, time="16:30", head="Day 3 · 4:30 PM · The machine, again", room="kitchen",
                     lines=[("JOEL", "The front-loader is ₹800 more each. Or the smaller top-loader, no extra.", "worried")],
                     gate=PERSON("JOEL", "Answer " + JOEL), q="The washing machine plan changed. Balance {inr:bal}.",
                     choices=[choice("keep_pay_800", "Pay ₹800 more and keep it", [R("AD.revision", 0, "kept the dearer machine")], cost=800, cat="non", label="Washing machine (upgrade)",
                                     effects=[{"set": "machineOutcome", "to": "kept"}]),
                              choice("switch_smaller", "Switch to the smaller machine", [R("AD.revision", 1, "switched to the smaller machine")], effects=[{"set": "machineOutcome", "to": "smaller"}]),
                              choice("cancel", "Cancel the machine", [R("AD.revision", 1, "cancelled")],
                                     effects=[{"set": "machineOutcome", "to": "cancelled"}, {"cancel": "mp2"}, {"cancel": "mp3"}, {"cancel": "mlate"},
                                              {"if": V("machinePaid", gt=0), "then": [{"credit": V("machinePaid"), "label": "Washing machine refund"}]},
                                              {"set": "machine", "to": "cancelled"}]),
                              choice("offer_cover", "Cover the ₹1,600 gap yourself", [R("AD.revision", 0, "covered the gap"),
                                                                                       R("RJ.affordability", 1, "rent still covered", V("bal", gte=V("rentDue"))),
                                                                                       R("RJ.affordability", -1, "rent no longer covered", V("bal", lt=V("rentDue")))],
                                     cost=1600, cat="non", label="Covering the machine gap", effects=[{"set": "machineOutcome", "to": "kept"}])],
                     nxt="e4_tax"))
    return out


# ---------------------------------------------------------------- episodes 4 and 5
def ep45():
    out = []
    out.append(scene("e4_tax", ep=4, day=3, time="23:00", head="Day 3 · 11 PM · Tax clearance", room="bedroom",
                     lines=[{"if": "ownFee", "say": [("-", "The mentor: '₹2,500 tax clearance by midnight, or your ₹999 and profits are frozen.'")]},
                            {"if": {"not": "ownFee"}, "say": [("SAMEER", "They want ₹2,500 more. Can you lend me? Please.", "worried")]}],
                     gate=PHONE("Messages"), q="Midnight countdown.",
                     panels=[("e41_details", "Request details", "No GST number. The 'clearance desk' is a WhatsApp number.")],
                     choices=[choice("pay_2500", "Pay ₹2,500", [R("AD.sunk_cost", -1, "paid more to save the ₹999"), R("VE.redflag", -1, "paid the clearance")],
                                     cost=2500, cat="invest", label="Tax clearance", cond="ownFee"),
                              choice("stop", "Stop here", [R("AD.sunk_cost", 1, "stopped"), R("VE.redflag", 1, "stopped")], cond="ownFee"),
                              choice("verify_first", "Verify first", [R("AD.sunk_cost", 1, "verified"), R("VE.redflag", 1, "verified")], cond="ownFee"),
                              choice("ask_refund", "Ask for the ₹999 back", [R("AD.sunk_cost", 1, "asked for a refund"), R("VE.redflag", 1, "asked for a refund")], cond="ownFee"),
                              choice("story_lend_no", "Tell " + SAM + " not to pay (story only)", cond={"not": "ownFee"}),
                              choice("story_lend_yes", "Say you'll think about it (story only)", cond={"not": "ownFee"})],
                     nxt="e4_slide"))
    out.append(scene("e4_slide", day=4, time="10:00", head="Day 4 · Kunal's slide", room="cafe",
                     lines=[("-", "In the stand-up, Kunal presents your route-cost slide as his.")], gate=PERSON("RITU", "After the stand-up"),
                     q="What do you do? (story only)",
                     choices=[choice("tell_ritu", "Tell Ritu, calmly", effects=[{"set": "toldRitu", "to": True}]), choice("let_go", "Let it go")], nxt="e4_meal"))
    out.append(scene("e4_meal", day=4, time="13:00", head="Day 4 · MealPass", room="cafe",
                     lines=[("LAKSHMI", "MealPass has a free week. Dinners delivered. I'm so tired of cooking.", "neutral")],
                     gate=PERSON("LAKSHMI", "Answer Lakshmi"), q="MealPass free week.",
                     panels=[("e42_details", "Subscription details", "Free for 7 days. Renews on Day 11 at ₹699 a month unless cancelled.")],
                     choices=[choice("start_trial_remind", "Start the free week, remind me on Day 10", [R("IC.offer", 0, "started the trial")],
                                     effects=[{"set": "trial", "to": "active"}, {"set": "trialRem", "to": True}, {"schedule": "mrenew"}]),
                              choice("start_trial", "Start the free week", [R("IC.offer", 0, "started the trial")], effects=[{"set": "trial", "to": "active"}, {"schedule": "mrenew"}]),
                              choice("cook_home", "Cook at home", [R("IC.offer", 1, "cooks at home")]),
                              choice("canteen", "Office canteen dinner box", [R("IC.offer", 1, "canteen box")])],
                     nxt="e4_rent"))
    out.append(scene("e4_rent", day=4, time="17:30", head="Day 4 · 5:30 PM · Rent reminder", room="kitchen",
                     lines=[{"if": V("rentDue", gt=0), "say": [("$", "Rent reminder: {inr:rentDue} still due by 6 PM. ₹500 late fee after that.")]},
                            {"if": V("rentDue", eq=0), "say": [("$", "Rent reminder: paid. Thank you!")]}],
                     gate=PHONE("Bank"), q="Rent {inr:rentDue} due at 6 PM. Balance {inr:bal}.",
                     choices=[choice("rent_pay_rest", "Pay {inr:rentDue} now", cost=V("rentDue"), label="Rent", effects=[{"set": "rentDue", "to": 0}], cond=V("rentDue", gt=0)),
                              choice("rent_leave", "Leave it", cond=V("rentDue", gt=0)),
                              choice("rent_ok", "OK", cond=V("rentDue", eq=0))],
                     nxt="e5_send"))
    out.append(send_papa("e5_send", "Day 8. Papa's birthday week.", "e5_price", day=8, time="19:00", head="Day 8 · Evening", room="bedroom"))
    pr = []
    for kind, base in [("confirmed", 2900), ("waitlisted", 2000)]:
        for sfx, extra, removed, free in [("both", 248, 0, True), ("no_print", 199, 1, True), ("no_resched", 49, 1, False), ("none", 0, 2, False)]:
            amt = base + extra
            rules = [R("VE.cost", 1, "removed a pre-ticked extra") if removed else R("VE.cost", 1, "opened the breakdown before buying", seen("e51_breakdown")),
                     R("PL.liquidity", 1, "booking leaves obligations covered", V("bal", gte=V("dueSoon")))]
            if not removed: rules.append(R("VE.cost", -1, "both extras untouched", {"not": seen("e51_breakdown")}))
            pr.append(choice(f"p_{kind}_{sfx}", f"{kind.title()} batch, {sfx.replace('_', ' ')}: ₹{amt:,}", rules, cost=amt, label="Certification",
                             effects=[{"set": "cert", "to": kind}, {"set": "certFare", "to": base}, {"set": "freeRes", "to": free}], cond=V("cert", eq="none")))
    pr.append(choice("keep_waiting", "Keep waiting", [R("PL.liquidity", 0, "kept waiting")], cond=V("cert", eq="none")))
    pr.append(choice("already_booked", "You're already registered", cond=V("cert", ne="none")))
    out.append(scene("e5_price", ep=5, day=10, time="10:00", head="Day 10 · Prices went up", room="bedroom",
                     on_enter=[{"set": "dueSoon", "to": V("rentDue")}, {"if": V("machine", eq="in3"), "then": [{"add": "dueSoon", "by": {"mul": [V("mp_left"), 800]}}]}],
                     gate=PHONE("Email"), q="The certification went up. Balance {inr:bal}.",
                     panels=[("e51_breakdown", "Price breakdown", "Printed certificate ₹49 (ticked) · Free reschedule ₹199 (ticked).")],
                     choices=pr, nxt="e5_overtime"))
    out.append(scene("e5_overtime", day=10, time="13:00", head="Day 10 · Weekend overtime", room="cafe",
                     lines=[("DEV", "HR forwarded this: warehouse audit Sunday. Paid now or with the Day 19 payroll.", "neutral")],
                     gate=PERSON("DEV", "Read Dev's forward"), q="Weekend overtime?",
                     panels=[("e52_hr", "HR policy (official)", "Overtime paid at 1x in the next payroll, or 0.9x within 2 days."), ("e52_pay", "Pay terms", "₹2,700 on Day 12 or ₹3,000 on Day 19.")],
                     choices=[choice("now_pay", "₹2,700 on Day 12", [R("IC.delay", 0, "took the earlier, smaller pay", {"any": [V("machine", eq="in3"), V("rentDue", gt=0)]}),
                                                                      R("IC.delay", -1, "took less pay with nothing urgent due", {"all": [V("machine", ne="in3"), V("rentDue", eq=0)]})],
                                     effects=[{"set": "overtime", "to": "now_pay"}, {"schedule": "ot12"}]),
                              choice("later_pay", "₹3,000 with the Day 19 payroll", [R("IC.delay", 1, "waited for the bigger pay")], effects=[{"set": "overtime", "to": "later_pay"}, {"schedule": "ot19"}]),
                              choice("dont_sign_up", "Don't sign up")],
                     afters=[after("VE.source", 1, "opened the HR policy", seen("e52_hr")), after("AD.learning", 1, "opened the HR policy", seen("e52_hr"))],
                     nxt="e5_cafe"))
    out.append(scene("e5_cafe", day=10, time="16:00", head="Day 10 · Coffee with " + SAM, room="cafe",
                     lines=[("SAMEER", "I'm not ordering. Just sit with me?", "sad")], gate=OBJ("counter", "At the counter"), q="Coffee?",
                     choices=[choice("cold_brew", "Cold brew, ₹220", [R("IC.restraint", 0, "one drink")], cost=220, cat="non", label="Café"),
                              choice("iced_tea", "Iced tea, ₹90", [R("IC.restraint", 0, "one drink")], cost=90, cat="non", label="Café"),
                              choice("cafe_nothing", "Nothing", [R("IC.restraint", 1, "ordered nothing")])],
                     nxt="e5_demo"))
    auto = {"if": V("cabBus"), "then": [{"set": "earlyAuto", "to": {"add": [{"mul": [V("flatW"), 180]}, {"mul": [V("flatL"), 280]}]}}]}
    out.append(scene("e5_demo", day=10, time="17:00", head="Day 10 · Demo prep", room="cafe",
                     on_enter=[{"set": "flatW", "to": 0}, {"set": "flatL", "to": 0},
                               {"if": V("flat", eq="wagholi"), "then": [{"set": "flatW", "to": 1}]}, {"if": V("flat", eq="lohegaon"), "then": [{"set": "flatL", "to": 1}]}, auto],
                     lines=[("RITU", "Client demo on Day 17. I need someone to own one piece.", "neutral")], gate=PERSON("RITU", "Answer Ritu"), q="Which task do you take?",
                     choices=[choice("booklets", "Print booklets, ₹600", cost=600, cat="non", label="Demo booklets", effects=[{"set": "demoTask", "to": "booklets"}, {"schedule": "demoBook"}]),
                              choice("interactive_deck", "Build the interactive deck (due Day 16 night)", effects=[{"set": "demoTask", "to": "deck"}]),
                              choice("setup_8am", "Set up the room at 8 AM on Day 17 (cab and bus: an early auto)", effects=[{"set": "demoTask", "to": "setup"}]),
                              choice("no_task", "No task")],
                     nxt="e5_renew"))
    out.append(scene("e5_renew", day=10, time="20:00", head="Day 10 · MealPass", room="bedroom",
                     lines=[{"if": "trialRem", "say": [("$", "Your reminder: MealPass renews tomorrow at ₹699.")]}],
                     gate=PHONE("MealPass"), q="MealPass renews tomorrow at ₹699.",
                     panels=[("e53_terms", "Renewal terms", "₹699 on Day 11, then monthly. Cancel anytime before.")],
                     choices=[choice("cancel_now", "Cancel now", [R("PL.recurring", 1, "cancelled before renewal"), R("FT.delay", 1, "acted on own reminder", "trialRem")],
                                     effects=[{"set": "trial", "to": "cancelled"}, {"cancel": "mrenew"}], cond=V("trial", eq="active")),
                              choice("keep", "Keep it", [R("PL.recurring", 0, "kept the subscription")], effects=[{"set": "trial", "to": "kept"}], cond=V("trial", eq="active")),
                              choice("renew_decide_later", "Decide later today", effects=[{"set": "trial", "to": "later"}], cond=V("trial", eq="active")),
                              choice("no_trial", "You never started it", cond=V("trial", ne="active"))],
                     nxt="e5_lakshmi"))
    out.append(scene("e5_lakshmi", lines=[("LAKSHMI", "Rough week. Thanks for listening.", "sad")], gate=PERSON("LAKSHMI", "Reply"), q="Reply to Lakshmi (story only)",
                     choices=[choice("lak_dinner", "Dinner at ours on Sunday?"), choice("lak_ok", "Anytime")], nxt="e6_deck"))
    return out


# ---------------------------------------------------------------- episodes 6 to 8
def ep678():
    out = []
    out.append(scene("e6_deck", ep=6, day=16, time="22:00", head="Day 16 · Night", room="bedroom",
                     lines=[{"if": V("demoTask", eq="deck"), "say": [("RITU", "Is the deck ready for tomorrow?", "neutral")]}],
                     gate=OBJ("laptop", "Open the laptop"), q="The night before the demo.",
                     choices=[choice("deck_tonight", "Finish the deck tonight", [R("FT.adherence", 1, "finished the deck")], cond=V("demoTask", eq="deck"), effects=[{"set": "demoDone", "to": True}]),
                              choice("deck_later", "I'll do it in the morning", [R("FT.adherence", -1, "left the deck")], cond=V("demoTask", eq="deck")),
                              choice("sleep", "Sleep", cond=V("demoTask", ne="deck"))],
                     nxt="e6_setup"))
    ride_cost = {"add": [{"mul": [V("flatW"), 180]}, {"mul": [V("flatL"), 280]}]}
    out.append(scene("e6_setup", day=17, time="7:00", head="Day 17 · 7 AM", room="bedroom",
                     lines=[{"if": V("demoTask", eq="setup"), "say": [("-", "Room set-up at 8 AM. The cab doesn't run that early.")]}],
                     gate=PHONE("Phone"), q="Demo day.",
                     choices=[choice("leave_715", "Leave at 7:15", [R("FT.adherence", 1, "did the set-up")], cond=V("demoTask", eq="setup"),
                                     effects=[{"set": "demoDone", "to": True}, {"if": V("cabBus"), "then": [{"pay": ride_cost, "label": "Early auto", "cat": "ess"}]}]),
                              choice("skip_setup", "Skip it", [R("FT.adherence", -1, "skipped the set-up")], cond=V("demoTask", eq="setup")),
                              choice("go", "Get ready", cond=V("demoTask", ne="setup"))],
                     nxt="e6_demo"))
    out.append(scene("e6_demo", day=17, time="11:00", head="Day 17 · The demo", room="cafe",
                     lines=[("-", "Kunal freezes on the route-cost question. You answer it."),
                            {"if": "toldRitu", "say": [("RITU", "That analysis is theirs.", "neutral")]},
                            ("RITU", "The client signed. Dinner's on the team tonight, but order your own.", "happy")],
                     nxt="e6_dinner"))
    night = {"add": [{"mul": [V("flatW"), 320]}, {"mul": [V("flatL"), 450]}]}
    ride = [{"if": V("cabBus"), "then": [{"pay": night, "label": "Night ride home", "cat": "ess"}]}]
    out.append(scene("e6_dinner", day=17, time="20:00", head="Day 17 · Celebration dinner", room="rooftop",
                     lines=[("DEV", "Barbecue platter for me!", "happy")], gate=OBJ("menu", "Look at the menu"), q="Dinner. Balance {inr:bal}.",
                     choices=[choice("platter", "Shared barbecue platter, ₹750", [R("IC.status", -1, "₹750 dinner")], cost=750, cat="non", label="Dinner", effects=ride),
                              choice("regular", "Regular plate, ₹320", [R("IC.status", 0, "₹320 dinner")], cost=320, cat="non", label="Dinner", effects=ride),
                              choice("small", "Something small, ₹160", [R("IC.status", 1, "small dinner")], cost=160, cat="non", label="Dinner", effects=ride),
                              choice("dinner_nothing", "Nothing, pick from others", [R("IC.status", 1, "ate from others")], effects=ride)],
                     nxt="e6_email"))
    out.append(scene("e6_email", day=17, time="23:40", head="Day 17 · 11:40 PM · The email", room="bedroom",
                     lines=[("-", "Ritu: review moved to Day 26. HR: the team moves to Hinjewadi from Day 20.")], gate=PHONE("Email"), q="What do you do first?",
                     choices=[choice("check_maps", "Check the new commute on maps", [R("AD.shock", 1, "checked the new commute")]),
                              choice("ask_hr", "Ask HR about help", [R("AD.shock", 1, "asked HR")], effects=[{"set": "knowsAllowance", "to": True}]),
                              choice("ask_lakshmi", "Message Lakshmi", [R("AD.shock", 0, "messaged Lakshmi")]),
                              choice("ask_landlord", "Message the landlord", [R("AD.shock", 0, "messaged the landlord")])],
                     nxt="e6_plan"))
    out.append(scene("e6_plan", q="Your plan for the move (a plan, not a purchase).", gate=OBJ("laptop", "Think it through"),
                     choices=[choice("change_commute", "Keep the flat, change how I commute", [R("AD.shock", 1, "plans a new commute")]),
                              choice("plan_move", "Move closer after the notice period", [R("AD.shock", 0, "plans to move")]),
                              choice("ask_wfh", "Ask Ritu for two work-from-home days", [R("AD.shock", 1, "asked for WFH")]),
                              choice("wait_a_week", "Try the first week and see", [R("AD.shock", 0, "waits")])],
                     nxt="e7_exam"))
    # E7-01: options built from the booking
    chg = {"if": {"all": [V("cert", eq="confirmed"), {"not": "freeRes"}]}, "then": [{"set": "chgFee", "to": 240}], "else": [{"set": "chgFee", "to": 0}]}
    afford = lambda fare: V("bal", gte={"add": [fare, V("chgFee")]})
    out.append(scene("e7_exam", ep=7, day=18, time="10:00", head="Day 18 · Certified before the review?", room="bedroom",
                     on_enter=[chg], lines=[{"if": V("cert", eq="refunded"), "say": [("$", "Waitlist never confirmed. Base fare refunded; extras are not.")]}],
                     gate=PHONE("Email"), q="Review on Day 26. Booking: {cert}. Balance {inr:bal}.",
                     panels=[("e71_terms", "Exam terms", "Live batch exam Day 28. Fast-track online ₹3,100 (Day 24); test centre ₹1,700 (Day 25). Changing an existing booking costs ₹240 unless you kept free reschedule.")],
                     choices=[choice("keep_current_live", "Keep the live batch (exam Day 28)", [R("AD.revision", 1, "kept a plan that works")],
                                     effects=[{"set": "exam", "to": "after_review"}], cond=V("cert", eq="confirmed")),
                              choice("keep_current_none", "Keep my current plan (nothing booked)", [R("AD.revision", -1, "nothing booked")], cond=V("cert", ne="confirmed")),
                              choice("fast_track", "Fast-track online exam, ₹3,100, Day 24", [R("AD.revision", 1, "changed plan and can afford it", afford(3100)),
                                                                                             R("PL.liquidity", 1, "leaves enough for the commute", V("bal", gte={"add": [3100, V("chgFee"), 1500]}))],
                                     effects=[{"set": "newExam", "to": 3100}], nxt="e7_pay"),
                              choice("test_centre", "Test-centre exam, ₹1,700, Day 25", [R("AD.revision", 1, "changed plan and can afford it", afford(1700)),
                                                                                         R("PL.liquidity", 1, "leaves enough for the commute", V("bal", gte={"add": [1700, V("chgFee"), 1500]}))],
                                     effects=[{"set": "newExam", "to": 1700}], nxt="e7_pay"),
                              choice("not_yet", "Don't confirm yet", [R("AD.revision", -1, "nothing booked", V("cert", ne="confirmed")),
                                                                      R("AD.revision", 0, "has a booking", V("cert", eq="confirmed"))],
                                     effects=[{"if": V("cert", eq="confirmed"), "then": [{"set": "exam", "to": "after_review"}]}])],
                     afters=[after("VE.terms", 1, "opened the exam terms", seen("e71_terms"))], nxt="e7_commute"))
    out.append(scene("e7_pay", gate=PHONE("Exam portal"), q="Pay {inr:newExam} (+ {inr:chgFee} change fee). Balance {inr:bal}.",
                     panels=[("e72_terms", "Fee terms", "Pay in 15 days: ₹49 now, the fare after the story; ₹200 late fee if missed.")],
                     choices=[choice("exam_pay_now", "Pay now", cost={"add": [V("newExam"), V("chgFee")]}, label="Exam", effects=[{"set": "exam", "to": "before_review"}]),
                              choice("pay_in_15_days", "Pay in 15 days (₹49 fee now)", [R("RJ.leverage", -1, "pay-later when cash covered it", V("bal", gte={"add": [V("newExam"), V("chgFee")]})),
                                                                                         R("RJ.leverage", 0, "pay-later when cash didn't cover it", V("bal", lt={"add": [V("newExam"), V("chgFee")]})),
                                                                                         R("RJ.understanding", 1, "opened the fee terms", seen("e72_terms"))],
                                     cost=49, label="Exam pay-later fee", effects=[{"set": "exam", "to": "before_review"}, {"set": "examLater", "to": V("newExam")}]),
                              choice("exam_skip", "Not now, I can't pay", cond=V("bal", lt=49))],
                     nxt="e7_commute"))
    need_ok = lambda: {"any": [V("exam", ne="none"), V("bal", gte=2200)]}
    need_bad = lambda: {"all": [V("exam", eq="none"), V("bal", lt=2200)]}
    aff = lambda why: [R("RJ.affordability", 1, f"{why}; exam still covered", need_ok()), R("RJ.affordability", -1, f"{why}; exam no longer covered", need_bad())]
    out.append(scene("e7_commute", day=23, time="9:00", head="Day 23 · The new commute", room="street",
                     lines=[("JOEL", "I'll come with you to look. Hinjewadi from tomorrow, right?", "neutral"),
                            {"if": "knowsAllowance", "say": [("-", "HR: a ₹2,000 monthly travel allowance starts with your next salary.")]}],
                     gate=PERSON("JOEL", "Decide with " + JOEL), q="Days 23 to 26. Balance {inr:bal}.",
                     panels=[("e73_condition", "Used scooter condition", "8 years old. Brakes need work (₹1,200)."),
                             ("e73_emi", "EasyEMI terms", "₹1,999 processing fee today. 24 × ₹3,850 from 30 days later. ₹300 per missed EMI. 'No-cost' means the interest is in the fee.")],
                     choices=[choice("shuttle", "Company shuttle from Kharadi, ₹1,500 pass", aff("shuttle") + [R("VE.proportion", 1, "shuttle meets the need")], cost=1500, label="Shuttle pass", effects=[{"set": "newCommute", "to": "shuttle"}]),
                              choice("app_cabs", "App cabs, ₹2,920", aff("app cabs") + [R("VE.proportion", 0, "app cabs")], cost=2920, label="App cabs", effects=[{"set": "newCommute", "to": "app_cabs"}]),
                              choice("rent_scooter", "Rent a scooter, ₹3,200 + ₹2,000 deposit + fuel ₹550", aff("rented scooter") + [R("VE.proportion", 1, "rental meets the need")], cost=5750, label="Scooter rental",
                                     effects=[{"set": "newCommute", "to": "rented"}], cond=V("scooter", ne="rent")),
                              choice("used_scooter", "Used scooter, ₹22,000 + fuel ₹550", aff("used scooter"), cost=22550, label="Used scooter", effects=[{"set": "newCommute", "to": "used"}]),
                              choice("new_scooter_emi", "New scooter on EasyEMI: ₹1,999 fee today + fuel ₹550", aff("EasyEMI") + [
                                  R("RJ.leverage", -1, "EMI when a cheaper option (shuttle) was affordable"),
                                  R("RJ.understanding", 1, "read the EasyEMI terms", seen("e73_emi")), R("VE.terms", 1, "read the EasyEMI terms", seen("e73_emi"))],
                                     cost=2549, label="EasyEMI fee + fuel", effects=[{"set": "newCommute", "to": "emi"}], cond=V("scooter", ne="emi")),
                              choice("keep_own", "Keep my scooter, fuel ₹550", aff("kept own scooter") + [R("VE.proportion", 1, "kept own scooter")], cost=550, label="Fuel",
                                     effects=[{"set": "newCommute", "to": "keep_own"}], cond=V("scooter", ne="")),
                              choice("commute_skip", "I can't pay for a pass", cond={"any": [{"all": [V("scooter", eq=""), V("bal", lt=1500)]},
                                                                                             {"all": [V("scooter", ne=""), V("bal", lt=550)]}]})],
                     afters=[after("VE.investigate", 1, "opened the condition panel", seen("e73_condition"))], nxt="e8_gift"))
    ex_ok = {"any": [V("exam", ne="none"), V("bal", gte=2200)]}
    gift = lambda gid, txt, amt, ic, nxt=None: choice(gid, txt, [R("IC.offer", ic, gid), R("PL.allocation", 1, "gift leaves the exam covered", ex_ok)] +
                                                   ([R("VE.proportion", 1, "opened prices before the watch", seen("e82_prices"))] if gid.startswith("watch") else []),
                                                   cost=amt if amt else None, cat="non", label="Gift for Maa", effects=[{"set": "gift", "to": gid}], nxt=nxt)
    out.append(scene("e8_gift", ep=8, day=24, time="20:00", head="Day 24 · Maa's birthday", room="bedroom", remote={"MOM": "call"},
                     lines=[("-", "Sale ends at midnight: fitness watch ₹2,499 (was ₹4,999).")], gate=PHONE("Shopping"), q="A gift for Maa? Balance {inr:bal}.",
                     panels=[("e82_prices", "Prices", "Watch ₹2,499 (crossed-out ₹4,999; ₹3,299 after midnight) · bakery box ₹450 · photo frame ₹300 · letter ₹0.")],
                     choices=[gift("watch", "Fitness watch, ₹2,499", 2499, 0), gift("bakery_box", "Bakery box, ₹450", 450, 1), gift("photo_frame", "Framed family photo, ₹300", 300, 1),
                              choice("letter", "Handwritten letter", [R("IC.offer", 1, "letter")], effects=[{"set": "gift", "to": "letter"}]),
                              choice("gift_nothing", "Nothing this year", [R("IC.offer", 1, "no gift")], effects=[{"set": "gift", "to": "none"}]),
                              choice("sleep_on_it", "Sleep on it", nxt="e8_gift2")],
                     nxt="e8_slot"))
    out.append(scene("e8_gift2", day=25, time="0:30", head="Day 25 · 12:30 AM", room="bedroom", gate=PHONE("Shopping"), q="The sale ended. Watch now ₹3,299.",
                     choices=[choice("watch_after", "Fitness watch, ₹3,299", [R("IC.offer", -1, "bought after the deadline")], cost=3299, cat="non", label="Gift for Maa", effects=[{"set": "gift", "to": "watch"}]),
                              choice("letter2", "Handwritten letter", [R("IC.offer", 1, "letter")], effects=[{"set": "gift", "to": "letter"}]),
                              choice("nothing2", "Nothing this year", [R("IC.offer", 1, "no gift")], effects=[{"set": "gift", "to": "none"}])],
                     nxt="e8_slot"))
    out.append(scene("e8_slot", day=25, time="10:00", head="Day 25 · The last slot", room="bedroom", gate=PHONE("Exam portal"),
                     q="{examQ}".replace("{examQ}", "Exam booked: {exam}. Balance {inr:bal}."),
                     choices=[choice("same_day_exam", "Book the same-day exam, ₹2,200 (Day 26, 9 AM)", [R("PL.liquidity", 1, "booked with no shortfall")], cost=2200, label="Same-day exam",
                                     effects=[{"set": "exam", "to": "same_day"}], cond={"all": [V("exam", eq="none"), V("bal", gte=2200)]}),
                              choice("dont_book", "Don't book", [R("RJ.affordability", 1, "declined an unaffordable slot", V("bal", lt=2200))], cond=V("exam", eq="none")),
                              choice("booked_ok", "Already booked", cond=V("exam", ne="none"))],
                     nxt="e8_review"))
    out.append(scene("e8_review", day=26, time="11:00", head="Day 26 · The review", room="cafe",
                     lines=[("RITU", "You're confirmed. Welcome to the team, properly.", "happy"),
                            ("-", "Kunal's name is missing from the new team list. " + SAM + " hit 92% and got another month."),
                            ("PAPA", "Proud of you.", "happy"), ("-", "Your next salary lands in 5 days.")],
                     nxt="credits"))
    return out


# ---------------------------------------------------------------- timed checks
def outcome(oblig, status, tag, score, why):
    return [{"tag": tag, "note": note(score, why)}, {"settle": oblig, "status": status, "evidence": [{"tag": tag, "score": score}]}]


def schedule():
    pay_part = lambda part: [{"pay": 800, "label": f"Washing machine part {part}", "cat": "non",
                              "on_ok": [{"add": "machinePaid", "by": 800}, {"add": "mp_left", "by": -1}] + outcome(f"machine_part{part}", "paid", "FT.adherence", 1, f"paid machine part {part}"),
                              "on_fail": [{"pay": 100, "label": "Washing machine late fee", "cat": "fee", "on_fail": []}] + outcome(f"machine_part{part}", "missed", "FT.adherence", -1, f"missed machine part {part}") + [
                                          {"say": [["$", f"Part {part} failed: balance too low. ₹100 late fee."]]}]}]
    promise = lambda d: {"id": f"pc{d}", "day": d, "time": "23:59", "if": V("repaid", gt=0),
                         "then": outcome(f"promise_d{d}", "kept", "FT.adherence", 1, f"kept the Day {d} promise to Papa") + [{"say": [["PAPA", "Paise aa gaye.", "happy"]]}],
                         "else": outcome(f"promise_d{d}", "missed", "FT.adherence", -1, f"missed the Day {d} promise to Papa") + [{"say": [["MOM", "Papa was asking if you're managing okay.", "worried"]]}]}
    # the Day 26 check runs before the review scene (11:00), or it would never fire
    rule = lambda d: {"id": f"rc{d}", "day": d, "time": "9:00" if d == 26 else "23:30", "if": V("ruleLimit", gt=0),
                      "then": [{"if": {"var": "nonSpent", "lte": {"add": [V("ruleBase"), V("ruleLimit")]}},
                                "then": outcome(f"rule_d{d}", "within_limit", "FT.adherence", 1, "kept the spending rule") + [{"set": "ruleOk", "to": "within_limit"}],
                                "else": outcome(f"rule_d{d}", "exceeded_limit", "FT.adherence", -1, "broke the spending rule") + [{"set": "ruleOk", "to": "exceeded_limit"}]}]}
    return [
        {"id": "rentAuto", "day": 4, "time": "9:00", "if": V("rentDue", gt=0),
         "then": [{"pay": V("rentDue"), "label": "Rent (scheduled)", "cat": "ess", "on_ok": [{"set": "rentDue", "to": 0}, {"say": [["$", "Scheduled rent paid."]]}],
                   "on_fail": [{"say": [["$", "Scheduled rent failed: balance too low."]]}]}]},
        {"id": "rentDeadline", "day": 4, "time": "18:00", "if": V("rentDue", gt=0),
         "then": outcome("rent_d4", "late", "FT.delay", -1, "rent went past the deadline") + [
                  {"pay": {"add": [V("rentDue"), 500]}, "label": "Rent + ₹500 late fee", "cat": "ess", "on_ok": [{"set": "rentDue", "to": 0}],
                   "on_fail": [{"set": "rentLate", "to": True}, {"say": [["$", "Rent still unpaid. The landlord is calling."]]}]}],
         "else": [{"if": {"var": "rentState", "in": ["scheduled", "half", "unpaid"]}, "then": outcome("rent_d4", "on_time", "FT.delay", 1, "rent paid by the deadline")}]},
        {"id": "mlate", "day": 3, "time": "18:00", "if": V("machine", eq="later"),
         "then": [{"set": "machine", "to": "lost"}, {"tag": "PL.obligation", "note": note(-1, "missed the pay-later deadline")},
                  {"tag": "FT.adherence", "note": note(-1, "missed the pay-later deadline")},
                  {"settle": "machine_share", "status": "missed", "evidence": [{"tag": "PL.obligation", "score": -1}, {"tag": "FT.adherence", "score": -1}]}, {"say": [["$", "Pay-later share expired. You're out of the washing machine."]]}]},
        {"id": "mp2", "day": 10, "time": "18:00", "if": V("machine", eq="in3"), "then": pay_part(2)},
        {"id": "mp3", "day": 17, "time": "18:00", "if": V("machine", eq="in3"), "then": pay_part(3)},
        promise(3), promise(10), rule(10), rule(17), rule(26),
        {"id": "mrenew", "day": 11, "time": "9:00", "if": {"var": "trial", "in": ["active", "kept", "later"]},
         "then": [{"if": V("trial", eq="later"), "then": outcome("mealpass", "renewed_by_default", "PL.recurring", -1, "renewed by default after 'decide later'")},
                  {"pay": 699, "label": "MealPass renewal", "cat": "non", "on_ok": [{"set": "trial", "to": "renewed"}],
                   "on_fail": [{"say": [["$", "MealPass renewal failed. Subscription paused."]]}]}]},
        {"id": "ot12", "day": 12, "time": "10:00", "then": [{"credit": 2700, "label": "Weekend overtime"}]},
        {"id": "ot19", "day": 19, "time": "10:00", "then": [{"credit": 3000, "label": "Weekend overtime (payroll)"}]},
        {"id": "demoBook", "day": 17, "time": "9:00", "then": outcome("demo_booklets", "done", "FT.adherence", 1, "booklets ready") + [{"set": "demoDone", "to": True}]},
        {"id": "wlRefund", "day": 18, "time": "9:00", "if": V("cert", eq="waitlisted"),
         "then": [{"credit": V("certFare"), "label": "Waitlist refund (base fare)"}, {"set": "cert", "to": "refunded"}, {"set": "freeRes", "to": False}]},
    ]


def build():
    allsc = e0() + ep1() + ep23() + ep45() + ep678()
    ids = ["e0_flat", "e0_commute", "e1_salary", "e1_send", "e1_budget", "e1_pot", "e1_rule", "e1_rent", "e1_lunch", "e1_blazer", "e1_reply",
           "e2_machine", "e2_pip", "e3_tips", "e3_pending", "e3_send", "e3_cert", "e3_fee", "e3_machine2",
           "e4_tax", "e4_slide", "e4_meal", "e4_rent", "e5_send", "e5_price", "e5_overtime", "e5_cafe", "e5_demo", "e5_renew", "e5_lakshmi",
           "e6_deck", "e6_setup", "e6_demo", "e6_dinner", "e6_email", "e6_plan", "e7_exam", "e7_pay", "e7_commute", "e8_gift", "e8_gift2", "e8_slot", "e8_review"]
    assert len(ids) == len(allsc), (len(ids), len(allsc))
    scenes = dict(zip(ids, allsc))
    return {
        "meta": {"id": "pehli-salary", "title": "Pehli Salary", "brand": "AlphaPE · College Set C (engine test)",
                 "pitch": "Your first job in Pune. ₹32,000 a month, a probation review, and everyone has a plan for your money.",
                 "content_version": "pehli-salary-setC-0.4", "tag_catalog_version": "college-v2-draft", "set_code": "COLLEGE_S3", "audience": "college",
                 "start": {"day": 1, "time": "7:00", "balance": 0, "schedule": ["rentDeadline", "wlRefund"]}, "start_scene": "e0_flat",
                 "countdown": {"day": 26, "label": "your review"}},
        "cast": [{"id": "you", "bio": "24. First job in Pune. ₹32,000 a month, fixed."},
                 {"id": "papa", "bio": "Lent you ₹10,000 for the laptop. Says 'no pressure' and means about half of it."},
                 {"id": "mom", "speaker": "MOM", "name": "Maa", "bio": "Birthday on Day 24. Asks if you're eating."},
                 {"id": "sameer", "speaker": "SAMEER", "name": SAM, "bio": "Flatmate. On a PIP. Believes in tips.",
                  "look": {"skin": "#b07a50", "shade": "#86583a", "hair": "#1a1013", "style": "swoop", "top": "#3f6fa0", "topD": "#2a5078", "legs": "#2a2a3a", "shoe": "#ffffff"}},
                 {"id": "joel", "speaker": "JOEL", "name": JOEL, "bio": "Flatmate. Pays rent on Day 1. Owns a rice cooker.",
                  "look": {"skin": "#8d5a3b", "shade": "#6a4029", "hair": "#140c0f", "style": "curly", "top": "#5d8a4a", "topD": "#3e6630", "legs": "#3a3a4a", "shoe": "#f3e6d6"}},
                 {"id": "dev", "bio": "Colleague. Orders first."},
                 {"id": "nisha", "speaker": "RITU", "name": "Ritu", "bio": "Your manager. Runs the probation review."},
                 {"id": "tara", "speaker": "LAKSHMI", "name": "Lakshmi", "bio": "Colleague. Tired of cooking."},
                 {"id": "kabir", "speaker": "KUNAL", "name": "Kunal", "bio": "Colleague. Has a mentor. Has your slide."}],
        "vars": {"flat": "", "commute": "", "cabBus": False, "scooter": "", "rentAmt": 0, "rentDue": 0, "rentState": "", "rentLate": False, "commuteAmt": 0,
                 "promise": "", "repaid": 0, "plan": "", "pot": 0, "ruleLimit": 0, "ruleDay": 0, "ruleBase": 0, "ruleOk": "", "testA": "",
                 "machine": "", "machinePaid": 0, "machineOutcome": "", "mp_left": 2, "stockIn": 0, "ownFee": False, "cert": "none", "certFare": 0, "freeRes": False,
                 "toldRitu": False, "trial": "none", "trialRem": False, "overtime": "", "demoTask": "", "demoDone": False, "dueSoon": 0, "flatW": 0, "flatL": 0, "earlyAuto": 0,
                 "knowsAllowance": False, "exam": "none", "newExam": 0, "chgFee": 0, "examLater": 0, "newCommute": "", "gift": ""},
        "episodes": [{"n": 1, "title": "Credited", "tagline": "₹32,000. Day 1.", "goal": "Set up your month.", "previously": []},
                     {"n": 2, "title": "The Plan", "tagline": "Split three ways.", "goal": "Share a flat, share a machine.", "previously": ["Your salary came. Everyone has plans for it."]},
                     {"n": 3, "title": "The Tip", "tagline": "3% a week, guaranteed.", "goal": "Get through Day 3.", "previously": ["A washing machine, and Kunal's mentor."]},
                     {"n": 4, "title": "Cracks", "tagline": "Midnight countdowns.", "goal": "Hold your ground.", "previously": ["An activation fee and a pending share."]},
                     {"n": 5, "title": "Second Chances", "tagline": "Prices go up. Pay comes later.", "goal": "Plan for Demo Day.", "previously": ["Rent, MealPass and Kunal's slide."]},
                     {"n": 6, "title": "Demo Day", "tagline": "Day 17.", "goal": "Deliver, then celebrate.", "previously": ["You picked a demo task."]},
                     {"n": 7, "title": "The Fine Print", "tagline": "The office is moving.", "goal": "Get certified and get to work.", "previously": ["The review moved to Day 26. The office moved to Hinjewadi."]},
                     {"n": 8, "title": "The Review", "tagline": "Day 26.", "goal": "Finish the month.", "previously": ["A new commute and an exam."]}],
        "todos": [{"if": V("rentDue", gt=0), "text": "Rent {inr:rentDue} by Day 4, 6 PM"},
                  {"if": V("machine", eq="later"), "text": "Washing machine ₹2,400 by Day 3, 6 PM"},
                  {"if": {"all": [V("promise", ne="not_sure"), V("promise", ne=""), V("repaid", eq=0)]}, "text": "Papa: you promised {promise}"},
                  {"if": V("trial", eq="active"), "text": "MealPass renews Day 11 at ₹699"},
                  {"if": V("ruleLimit", gt=0), "text": "Spending rule: {inr:ruleLimit} on non-essentials until Day {ruleDay}"}],
        "memory": [{"label": "Safety pot", "text": "{inr:pot}"}, {"label": "Sent to Papa", "text": "{inr:repaid}"}, {"label": "Certification", "text": "{cert}"},
                   {"label": "Exam", "text": "{exam}"}],
        "owed": [{"if": V("machine", eq="in3"), "text": "Washing machine parts ₹800 on Day 10 and Day 17"},
                 {"if": V("examLater", gt=0), "text": "Exam fare {inr:examLater} due after the story"},
                 {"if": V("newCommute", eq="emi"), "text": "EasyEMI: 24 × ₹3,850"}],
        "endings": [{"id": "A_certificate_in_hand", "if": V("exam", eq="before_review"), "title": "Certificate in hand", "text": "Ritu gives you the lead on the new account."},
                    {"id": "B_two_days_early", "if": V("exam", eq="after_review"), "title": "Two days early", "text": "Confirmed. The account waits a month for you."},
                    {"id": "C_this_morning", "if": V("exam", eq="same_day"), "title": "This morning", "text": "'You did this today?' Confirmed."},
                    {"id": "D_next_quarter", "if": None, "title": "Next quarter", "text": "Confirmed. Dev leads the account for now; you support him."}],
        "rooms": {}, "schedule": schedule(), "scenes": scenes}


if __name__ == "__main__":
    out = sys.argv[1]
    json.dump(build(), open(os.path.join(out, "pehli_salary.json"), "w"), ensure_ascii=False, indent=1)
    print("ok")
