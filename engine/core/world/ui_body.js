/* ================= sound hooks on money ================= */
{
  const _p = G.pay,
    _c = G.credit;
  G.pay = function (a, ...r) {
    const ok = _p.call(G, a, ...r);
    if (a > 0) SND.sfx(ok ? "pay" : "decline");
    return ok;
  };
  G.credit = function (a, ...r) {
    const v = _c.call(G, a, ...r);
    if (a > 0) SND.sfx("credit");
    return v;
  };
}
/* ================= world: room, people, you ================= */
const stage = $("#stage"),
  world = $("#cam"),
  panel = $("#panel"),
  ctl = $("#ctl"),
  card = $("#card"),
  sheet = $("#sheet");
const meId = () => (S().f.avatar === "f" ? "youF" : "you");
const REM = (s, sp) => (REMOTE[s.vnode || s.node] || {})[sp];
const SLOTS = [50, 60, 70, 80];
let camX = 0,
  camF = 38;
function camTo(pct, inst) {
  camF = pct;
  const W = world.offsetWidth,
    V = stage.clientWidth;
  const t = Math.max(0, Math.min(W - V, (pct / 100) * W - V / 2));
  const moved = Math.abs(t - camX) > 4;
  camX = t;
  world.style.transition = inst ? "none" : "";
  world.style.transform = `translateX(${-t}px)`;
  if (inst) void world.offsetWidth;
  return moved && !inst;
}
const GATE = {
  e1d: { spot: "laptop", x: 84, y: 60, label: "Open your laptop" },
  e1h: { spot: "menu", x: 57, y: 78, label: "Look at the menu" },
  e5d: { spot: "counter", x: 70, y: 66, label: "Order at the counter" },
  e7c: { spot: "counter", x: 56, y: 70, label: "Talk to the shopkeeper" },
  e8c: { spot: "window", x: 60, y: 52, label: "Look in the shop window" },
};
const IDLE = {
  bedroom: [
    { x: 24, y: 42, label: "Calendar", act: "nb" },
    {
      x: 62,
      y: 58,
      label: "Wallet",
      say: (s) =>
        `${inr(s.bal)} in the bank. The wallet itself has ₹40 and a bus ticket.`,
    },
    {
      x: 90,
      y: 40,
      label: "Window",
      say: "Somewhere out there, a train goes home.",
    },
  ],
  living: [
    {
      x: 52,
      y: 34,
      label: "Photo wall",
      say: "Every photo has Rehan blinking in it.",
    },
    {
      x: 22,
      y: 62,
      label: "Sofa",
      say: "The sofa has eaten four remotes and one phone charger.",
    },
    {
      x: 86,
      y: 50,
      label: "Flat whiteboard",
      say: (s) =>
        `Flat board: "Rent ₹7,500 each, Day 4, 6 PM. NO EXCUSES." ${s.rent && s.rent.paid ? "Your name is ticked." : "Your name isn't ticked yet."}`,
    },
  ],
  kitchen: [
    {
      x: 89,
      y: 42,
      label: "Fridge note",
      say: "DO NOT TOUCH. Signed, Rehan. Nobody has ever obeyed it.",
    },
    {
      x: 30,
      y: 56,
      label: "Grocery jar",
      say: "The shared grocery jar. Three coins and a button.",
    },
    {
      x: 62,
      y: 46,
      label: "Shelf",
      say: "Maggi, more Maggi, and one brave packet of oats.",
    },
  ],
  rooftop: [
    {
      x: 30,
      y: 20,
      label: "Fairy lights",
      say: "Half of them flicker. Zoya calls it ambience.",
    },
    {
      x: 75,
      y: 48,
      label: "Railing",
      say: "The whole city is lit up. Diwali is getting closer.",
    },
  ],
  balcony: [
    {
      x: 30,
      y: 50,
      label: "Plants",
      say: "Ari's plants. Two alive, one being optimistic.",
    },
    {
      x: 75,
      y: 40,
      label: "Clothesline",
      say: "Someone's socks have been drying since August.",
    },
  ],
  street: [
    {
      x: 45,
      y: 52,
      label: "Chai stall",
      say: "₹10 chai. The best thing on this street.",
    },
    {
      x: 80,
      y: 50,
      label: "ATM",
      say: (s) => `ATM screen: available balance ${inr(s.bal)}.`,
    },
    {
      x: 15,
      y: 48,
      label: "Poster",
      say: "A poster: 'Diwali sale! Up to 70% off!' The 'up to' is very small.",
    },
  ],
  cafe: [
    {
      x: 30,
      y: 40,
      label: "Menu board",
      say: "Cold coffee ₹180. The same coffee in a jar: ₹240.",
    },
    {
      x: 80,
      y: 55,
      label: "Tip jar",
      say: "A tip jar labelled 'for our dreams'.",
    },
  ],
  shop: [
    {
      x: 30,
      y: 45,
      label: "Price tags",
      say: "Every tag says 'EMI available' bigger than the price.",
    },
    {
      x: 80,
      y: 50,
      label: "Display phone",
      say: "The display phone is chained to the table. Fair.",
    },
  ],
  home: [
    {
      x: 30,
      y: 50,
      label: "Diyas",
      say: "Mini has lined up diyas along the steps, counting them twice.",
    },
    {
      x: 75,
      y: 45,
      label: "Door",
      say: "The door you've been thinking about for 26 days.",
    },
  ],
};
let bgKey = "",
  bgFlip = 0,
  timer = null,
  mode = "play",
  auto = true,
  meX = 38;
try {
  const a = localStorage.getItem("gw_auto");
  if (a === "0") auto = false;
} catch (e) {}
function vtod(s) {
  return tod({ m: s.vm !== undefined ? s.vm : s.m });
}
function renderBg() {
  const s = S(),
    vb = s.vbg || s.bg || "bedroom",
    k = vb + "|" + vtod(s);
  if (k === bgKey) return;
  bgKey = k;
  bgFlip ^= 1;
  const a = $(bgFlip ? "#bgA" : "#bgB"),
    b = $(bgFlip ? "#bgB" : "#bgA");
  a.innerHTML = A.bgSVG(vb, vtod(s));
  a.classList.add("on");
  b.classList.remove("on");
  renderIdle();
  renderAmb(vb);
}
function renderAmb(vb) {
  world.querySelectorAll(".amb").forEach((e) => e.remove());
  const add = (cls, x, y, html) => {
    const d = document.createElement("div");
    d.className = "amb " + cls;
    d.style.left = x + "%";
    d.style.top = y + "%";
    d.innerHTML = html || "";
    world.appendChild(d);
  };
  if (vb === "street") {
    add("walker w1", 0, 44, A.charSVG("mira", true));
    add("walker w2", 0, 46, A.charSVG("rehan", true));
    add("steam", 44, 46, "<i></i><i></i><i></i>");
  }
  if (vb === "kitchen") add("steam", 40, 40, "<i></i><i></i><i></i>");
}
function onStage(sp) {
  const s = S(),
    id = STAGE[sp];
  if (!id) return null;
  if (REM(s, sp)) return null;
  if (id === "mini" && (s.vbg || s.bg) !== "home") return null;
  return id;
}
function joinCast(sp) {
  const s = S(),
    id = onStage(sp);
  if (!id) return;
  s.vcast = s.vcast || [];
  if (s.vcast.includes(id)) return;
  const max = 4;
  if (s.vcast.length >= max) s.vcast.shift();
  s.vcast.push(id);
  renderActors();
}
function renderActors() {
  const s = S(),
    c = s.vcast || [];
  for (const k in LIFE) delete LIFE[k];
  world.querySelectorAll(".actor:not(#me)").forEach((el) => {
    if (!c.includes(el.dataset.id)) el.remove();
  });
  c.forEach((id, i) => {
    let el = world.querySelector(`.actor[data-id="${id}"]`);
    const x = SLOTS[i % SLOTS.length];
    if (!el) {
      el = document.createElement("button");
      el.type = "button";
      el.className = "actor in" + (A.CH[id].small ? " small" : "");
      el.dataset.id = id;
      el.setAttribute("aria-label", `Talk to ${A.CH[id].n}`);
      el.dataset.ex = "neutral";
      el.innerHTML = A.charSVG(id, true, "neutral");
      el.style.left = x + (x > 50 ? 14 : -14) + "%";
      world.appendChild(el);
      requestAnimationFrame(() => {
        el.style.left = x + "%";
        el.classList.add("walk");
        setTimeout(() => el.classList.remove("walk", "in"), 700);
      });
      el.onclick = (e) => {
        if (mode === "gate" || mode === "idle") {
          e.stopPropagation();
          poke(id);
        }
      };
    } else el.style.left = x + "%";
    el.classList.toggle("flip", x < meX);
  });
}
function setSpeaker(sp) {
  world
    .querySelectorAll(".actor")
    .forEach((el) =>
      el.classList.toggle(
        "talk",
        el.dataset.id === STAGE[sp] || (sp === "YOU" && el.id === "me"),
      ),
    );
  // everyone else turns towards whoever is talking
  const who =
    sp === "YOU"
      ? $("#me")
      : world.querySelector(`.actor[data-id="${STAGE[sp]}"]`);
  if (!who) return;
  const wx = parseFloat(who.style.left);
  world.querySelectorAll(".actor").forEach((el) => {
    if (el === who) return;
    const x = parseFloat(el.style.left);
    el.classList.toggle("flip", wx < x);
  });
}
/* on your turn people shift their weight, take a step and come back, and look at you when you're close */
const LIFE = {};
function lifeTick(now) {
  if (!canMove()) return;
  const g = world.querySelector(".spot.gate");
  const gid = g && g.dataset.actor;
  world.querySelectorAll(".actor:not(#me)").forEach((el) => {
    const id = el.dataset.id;
    const L = (LIFE[id] = LIFE[id] || {
      next: now + 3000 + Math.random() * 4000,
      home: null,
      away: false,
    });
    const x = parseFloat(el.style.left);
    if (L.home === null) L.home = x;
    if (!el.classList.contains("walk") && Math.abs(x - meX) < 14)
      el.classList.toggle("flip", meX < x);
    if (id === gid || now < L.next) return;
    L.next = now + 5000 + Math.random() * 5000;
    const to = L.away
      ? L.home
      : Math.max(
          8,
          Math.min(
            92,
            L.home + (Math.random() < 0.5 ? -1 : 1) * (3 + Math.random() * 4),
          ),
        );
    if (Math.abs(to - meX) < 5) return;
    el.style.transition = "left .9s ease";
    el.classList.toggle("flip", to < x);
    el.classList.add("walk");
    el.style.left = to + "%";
    L.away = !L.away;
    setTimeout(() => {
      el.classList.remove("walk");
      el.classList.toggle("flip", meX < to);
    }, 900);
  });
}
/* ---- free movement: hold the pad or arrow keys, tap the floor, or tap a thing to walk to it ---- */
const MV = {
  dir: 0,
  target: null,
  cb: null,
  last: 0,
  stepAt: 0,
  speed: 26,
  moving: false,
  near: null,
};
function canMove() {
  return mode === "gate" && !busy() && panel.hidden;
}
function walkTo(x, cb) {
  MV.target = Math.max(4, Math.min(96, x));
  MV.cb = cb || null;
  MV.dir = 0;
}
function camFollow() {
  const W = world.offsetWidth,
    V = stage.clientWidth;
  const t = Math.max(0, Math.min(W - V, (meX / 100) * W - V / 2));
  camX = t;
  camF = meX;
  world.style.transform = `translateX(${-t}px)`;
}
function setMoving(on) {
  if (on === MV.moving) return;
  MV.moving = on;
  const me = $("#me");
  me.classList.toggle("walk", on);
  world.style.transition = on ? "none" : "";
  me.style.transition = "none";
  if (on) hideBubble();
  else renderActors();
}
function tick(now) {
  const dt = Math.min(0.05, (now - (MV.last || now)) / 1000);
  MV.last = now;
  let v = 0;
  if (canMove()) {
    if (MV.dir) v = MV.dir;
    else if (MV.target !== null) {
      const d = MV.target - meX;
      if (Math.abs(d) < 0.6) {
        MV.target = null;
        const cb = MV.cb;
        MV.cb = null;
        setMoving(false);
        cb && cb();
      } else v = Math.sign(d);
    }
  } else {
    MV.dir = 0;
    MV.target = null;
    MV.cb = null;
  }
  if (v) {
    setMoving(true);
    let nx = meX + v * MV.speed * dt;
    run().walk += (MV.speed * dt) / 10;
    if (MV.target !== null && Math.sign(MV.target - nx) !== v) nx = MV.target;
    meX = Math.max(4, Math.min(96, nx));
    const me = $("#me");
    me.style.left = meX + "%";
    me.classList.toggle("flip", v < 0);
    camFollow();
    if (now > MV.stepAt) {
      SND.sfx("step");
      MV.stepAt = now + 300;
    }
  } else if (MV.moving && MV.target === null) setMoving(false);
  updateNear();
  lifeTick(now);
  requestAnimationFrame(tick);
}
requestAnimationFrame(tick);
function things() {
  const s = S(),
    out = [];
  const g = world.querySelector(".spot.gate");
  if (g)
    out.push({
      x: parseFloat(g.style.left),
      label: g.dataset.label,
      gate: true,
      el: g,
    });
  world
    .querySelectorAll(".spot.idle")
    .forEach((el, i) =>
      out.push({
        x: parseFloat(el.style.left),
        label: el.dataset.label,
        el,
        sp: (IDLE[s.vbg || s.bg] || [])[i],
      }),
    );
  world.querySelectorAll(".actor:not(#me)").forEach((el) => {
    if (g && g.dataset.actor === el.dataset.id) return;
    out.push({
      x: parseFloat(el.style.left),
      label: `Talk to ${A.CH[el.dataset.id].n}`,
      actor: el.dataset.id,
      el,
    });
  });
  return out;
}
function updateNear() {
  const btn = $("#actBtn");
  let best = null;
  if (canMove()) {
    const c = things()
      .map((t) => ({ ...t, d: Math.abs(t.x - meX) }))
      .filter((t) => t.d < (t.gate ? 9 : 7));
    best = c.find((t) => t.gate) || c.sort((a, b) => a.d - b.d)[0] || null;
  }
  const key = best ? best.label + best.x : "";
  if (key === (MV.near && MV.near.key)) return;
  world.querySelectorAll(".near").forEach((e) => e.classList.remove("near"));
  MV.near = best ? { ...best, key } : null;
  if (best) {
    best.el.classList.add("near");
    btn.hidden = false;
    btn.querySelector("span").textContent = best.label;
    btn.classList.toggle("main", !!best.gate);
    SND.sfx("tap");
  } else btn.hidden = true;
}
function interact() {
  const t = MV.near;
  if (!t || !canMove()) return;
  SND.sfx("tap");
  if (t.gate) {
    const n = N[S().node];
    showPanel(n);
    return;
  }
  if (t.actor) {
    poke(t.actor);
    return;
  }
  if (t.sp) useSpot(t.sp);
}
function useSpot(sp) {
  const s = S();
  emit("object_inspected", {
    payload: {
      object: sp.label,
      room: s.vbg || s.bg,
      on_your_turn: mode === "gate",
    },
  });
  if (sp.act === "nb") {
    openNB();
    return;
  }
  const t = typeof sp.say === "function" ? sp.say(s) : sp.say;
  (s.f.looked = s.f.looked || {})[sp.label] = 1;
  bubbleAt($("#me"), "You", t, COL.YOU);
  clearTimeout(poke.t);
  poke.t = setTimeout(hideBubble, 3200);
}
function poke(id) {
  if (mode !== "idle" && mode !== "gate") return;
  emit("npc_talked", { payload: { npc: id, room: S().vbg || S().bg } });
  const line = {
    zoya: "Zoya: Don't disappear on me.",
    ari: "Ari: I'm fine. Mostly.",
    rehan: "Rehan: Have I told you about my contact?",
    mira: "Mira: Did you read the terms?",
    mini: "Mini: Did you bring sweets?",
  }[id];
  if (line) {
    const [n, t] = line.split(": ");
    bubbleAt(
      world.querySelector(`.actor[data-id="${id}"]`),
      n,
      t,
      COL[n.toUpperCase()],
    );
    clearTimeout(poke.t);
    poke.t = setTimeout(hideBubble, 2400);
  }
}
function renderIdle() {
  world.querySelectorAll(".spot.idle").forEach((e) => e.remove());
  const s = S();
  (IDLE[s.vbg || s.bg] || []).forEach((sp) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "spot idle";
    b.dataset.label = sp.label;
    b.style.left = sp.x + "%";
    b.style.top = sp.y + "%";
    b.innerHTML = `<i></i><span>${esc(sp.label)}</span>`;
    b.onclick = (e) => {
      e.stopPropagation();
      if (!canMove()) return;
      walkTo(sp.x, () => useSpot(sp));
    };
    world.appendChild(b);
  });
}

function setExpr(el, id, ex) {
  if (!el || el.dataset.ex === ex) return;
  el.dataset.ex = ex;
  el.innerHTML = A.charSVG(id, true, ex);
}
function relaxAll(except) {
  world.querySelectorAll(".actor").forEach((el) => {
    if (el === except) return;
    setExpr(el, el.id === "me" ? meId() : el.dataset.id, "neutral");
  });
}
/* ================= speech ================= */
function bubbleAt(el, name, text, color, cls) {
  const b = $("#bubble");
  b.className = "bubble " + (cls || "");
  b.innerHTML = `${name ? `<b style="color:${color || "#6b5a60"}">${esc(name)}</b>` : ""}<span>${esc(text)}</span>`;
  b.hidden = false;
  const sr = stage.getBoundingClientRect();
  let x = sr.width / 2,
    y = sr.height * 0.3;
  if (el) {
    const r = el.getBoundingClientRect();
    x = r.left - sr.left + r.width / 2;
    y = r.top - sr.top + r.height * 0.02;
  }
  const w = Math.min(sr.width - 24, 380);
  b.style.maxWidth = w + "px";
  const bw = Math.min(b.offsetWidth || w, w);
  let left = Math.max(12, Math.min(sr.width - bw - 12, x - bw / 2));
  b.style.left = left + "px";
  b.style.top = Math.max(64, y - b.offsetHeight - 10) + "px";
  b.style.setProperty(
    "--tail",
    Math.max(16, Math.min(bw - 16, x - left)) + "px",
  );
  b.classList.remove("pop");
  void b.offsetWidth;
  b.classList.add("pop");
}
function hideBubble() {
  $("#bubble").hidden = true;
}
function cine(t, cls) {
  const c = $("#cine");
  c.className = "cine " + (cls || "");
  c.innerHTML = t;
  c.hidden = false;
  c.classList.remove("pop");
  void c.offsetWidth;
  c.classList.add("pop");
}
function hideCine() {
  $("#cine").hidden = true;
}
function callw(sp, text, ex) {
  const s = S();
  SND.sfx($("#callw").hidden ? "ring" : "bubble");
  const id = STAGE[sp];
  const rm = REM(s, sp);
  const w = $("#callw");
  w.hidden = false;
  w.innerHTML = `<div class="ch-h"><div class="cav">${id ? A.charSVG(id, false, ex || "neutral") : IC.house}</div><div><small>${IC.call} ${rm === "msg" ? "Message" : "On a call"}</small><b>${esc(nameOf(sp))}</b></div></div><p class="pop">${esc(text)}</p>`;
}
function hideCall() {
  $("#callw").hidden = true;
}
function dur(t) {
  return Math.max(1900, Math.min(6800, 1300 + String(t).length * 42));
}
function show(e) {
  const s = S();
  s.cur = e;
  hideBubble();
  hideCine();
  if (e.k === "msg") {
    const sp = e.a;
    const isCall =
      REM(s, sp) ||
      sp === "HOME" ||
      sp === "GRANDFATHER" ||
      (sp === "MINI" && (s.vbg || s.bg) !== "home");
    const ex = emotionOf(e.b, e.x);
    if (isCall) {
      callw(sp, e.b, ex);
      setSpeaker("");
      relaxAll(null);
    } else {
      hideCall();
      joinCast(sp);
      const el = world.querySelector(`.actor[data-id="${STAGE[sp]}"]`);
      setSpeaker(sp);
      relaxAll(el);
      if (el) setExpr(el, STAGE[sp], ex);
      const go = () => {
        SND.sfx("bubble");
        bubbleAt(el, nameOf(sp), e.b, COL[sp]);
      };
      if (el && camTo(parseFloat(el.style.left))) setTimeout(go, 480);
      else go();
    }
    return dur(e.b);
  }
  hideCall();
  if (e.k === "me") {
    setSpeaker("YOU");
    relaxAll($("#me"));
    setExpr($("#me"), meId(), emotionOf(e.a, e.x));
    const go = () => {
      SND.sfx("bubble");
      bubbleAt($("#me"), "You", e.a, COL.YOU, "mine");
    };
    if (camTo(meX)) setTimeout(go, 480);
    else go();
    return dur(e.a);
  }
  if (e.k === "scene") {
    setSpeaker("");
    cine(esc(e.a));
    return dur(e.a);
  }
  if (e.k === "bank") {
    const me2 = moneyEmotion(e.a);
    if (me2) setExpr($("#me"), meId(), me2);
    SND.sfx("notif");
    setSpeaker("");
    cine(`${IC.bank}<span>${esc(e.a)}</span>`, "phone");
    return dur(e.a) + 400;
  }
  return 1200;
}

/* ================= flow ================= */
function applySet(e) {
  const s = S();
  const newDay = e.d !== undefined && e.d !== s.vd;
  if (e.bg !== undefined) {
    if (e.bg !== s.vbg) s.vcast = [];
    s.vbg = e.bg;
  }
  if (e.clear) {
    s.vcast = [];
    MV.target = null;
    MV.dir = 0;
    const me = $("#me");
    me.style.transition = "none";
    meX = 38;
    me.style.left = "38%";
    me.classList.remove("flip");
    camTo(44, true);
  }
  if (e.d !== undefined) {
    s.vd = e.d;
    s.vm = e.m;
  }
  s.vnode = e.node;
  renderBg();
  renderActors();
  renderHud();
  const vb = s.vbg || s.bg;
  SND.setMood(
    vb === "home"
      ? "home"
      : vb === "rooftop"
        ? "party"
        : s.ep === 4
          ? "tense"
          : vtod(s) === "night"
            ? "night"
            : "day",
  );
  return newDay;
}
function splash(day, sub) {
  SND.sfx("flip");
  const el = $("#splash");
  el.innerHTML = `<div class="cal"><small>Day</small><b>${day}</b><span>${27 - day > 0 ? `${27 - day} days to Diwali` : "Diwali"}</span></div>${sub ? `<p>${esc(sub)}</p>` : ""}`;
  el.hidden = false;
  el.classList.remove("pop");
  void el.offsetWidth;
  el.classList.add("pop");
}
function enter(id, noPlay) {
  const s = S(),
    n = N[id];
  if (!n) {
    console.error("missing node", id);
    return;
  }
  s.node = id;
  if (n.ep && n.ep !== s.ep) {
    s.ep = n.ep;
    s.chat = [];
    s.shown = 0;
    G.push("ep", n.ep);
  }
  let set = null;
  if (BGMAP[id]) {
    const nb = val(BGMAP[id], s);
    set = { bg: nb, node: id };
    if (nb !== s.bg) s.bg = nb;
  }
  if (n.at || n.head) {
    set = set || { node: id };
    set.clear = true;
    if (n.at) {
      set.d = n.at[0];
      set.m = n.at[1] * 60 + n.at[2];
    }
  }
  G.push("set", set || { node: id });
  if (n.at) G.advance(n.at[0], n.at[1], n.at[2]);
  if (n.head) G.push("hd", n.head);
  if (n.enter) n.enter(s);
  if (n.lines) {
    for (const l of val(n.lines, s)) {
      const [sp, tx] = l;
      if (sp === "-") G.push("scene", tx);
      else if (sp === "$") G.push("bank", tx);
      else if (sp === "*") G.push("sys", tx);
      else if (sp === "YOU") G.push("me", tx);
      else G.push("msg", sp, tx);
      if (l[2]) s.chat[s.chat.length - 1].x = l[2];
    }
  }
  if (SCR.node && SCR.node !== id) {
    const was = SCR.f,
      now = s.f,
      ch = {};
    for (const k of new Set([...Object.keys(was), ...Object.keys(now)]))
      if (
        JSON.stringify(was[k]) !== JSON.stringify(now[k]) &&
        !k.startsWith("p_") &&
        k !== "looked"
      )
        ch[k] = now[k] === undefined ? null : now[k];
    emit("screen_completed", {
      scene_id: SCR.node,
      payload: { screen: SCR.ui, changed: ch, balance: s.bal },
    });
    SCR.node = null;
  }
  emit("scene_entered", {
    scene_id: id,
    payload: {
      episode: s.ep || null,
      room: s.bg || null,
      time: G.clock(s.d, s.m),
      balance: s.bal,
    },
  });
  G.save();
  if (!noPlay) play();
}
const SCR = { node: null, ui: null, f: {} };
function busy() {
  return !card.hidden || !sheet.hidden || !$("#nb").hidden;
}
function play() {
  clearTimeout(timer);
  $("#splash").hidden = true;
  const s = S();
  if (busy()) return;
  if (run().pendingCheck) {
    run().pendingCheck = false;
    if (morningCheck()) return;
  }
  mode = "play";
  clearGate();
  while (s.shown < s.chat.length) {
    const e = s.chat[s.shown++];
    if (e.k === "set") {
      const nd = applySet(e.a);
      if (nd && e.a.clear) {
        const hd =
          s.chat[s.shown] && s.chat[s.shown].k === "hd"
            ? s.chat[s.shown].a.split(" · ").slice(-1)[0]
            : "";
        splash(s.vd, hd);
        run().pendingCheck = true;
        G.save();
        timer = setTimeout(play, 1500);
        return;
      }
      continue;
    }
    if (e.k === "hd") {
      setCap(e.a);
      continue;
    }
    if (e.k === "sys") {
      toast(e.a);
      continue;
    }
    if (e.k === "me" && e.c) continue;
    if (e.k === "ep") {
      emit("episode_started", { payload: { episode: e.a } });
      G.save();
      hideBubble();
      hideCine();
      hideCall();
      if (e.a > 1) epRecap(e.a);
      else {
        run().ep = { ep: 1, bal: s.bal, n: s.ledger.length };
        showEpisode(e.a);
      }
      return;
    }
    const d = show(e);
    G.save();
    if (auto) timer = setTimeout(play, d);
    else mode = "read";
    return;
  }
  // nothing left to say: what does the player do now?
  const n = N[s.node];
  if (n.choices || n.ui) {
    awaitPlayer(n);
    G.save();
    return;
  }
  if (n.next) {
    enter(val(n.next, s));
    return;
  }
}
function advance() {
  if (mode === "play" || mode === "read") {
    run().taps++;
    clearTimeout(timer);
    play();
  }
}
function skip() {
  if (mode !== "play" && mode !== "read") return;
  clearTimeout(timer);
  const s = S();
  run().skips++;
  emit("dialogue_skipped", {
    payload: { lines_left: s.chat.length - s.shown },
  });
  for (let i = 0; i < 400; i++) {
    if (s.shown < s.chat.length) {
      const e = s.chat[s.shown];
      if (e.k === "ep") {
        play();
        return;
      }
      s.shown++;
      if (e.k === "set") applySet(e.a);
      else if (e.k === "hd") setCap(e.a);
      else if (e.k === "sys") toast(e.a);
      else if (e.k === "msg") joinCast(e.a);
      continue;
    }
    const n = N[s.node];
    if (n.choices || n.ui) {
      hideBubble();
      hideCine();
      hideCall();
      awaitPlayer(n);
      G.save();
      return;
    }
    if (n.next) {
      enter(val(n.next, s), true);
      continue;
    }
    return;
  }
}

/* ================= morning phone check and episode recap ================= */
function dueSoon(s) {
  const out = todos(s).slice(0, 4);
  const KN = {
    rentPay: "Scheduled rent payment",
    rentDue: "Rent deadline",
    share: "Venue share deadline",
    inst: "Venue instalment ₹500",
    renew: "Mixroom renews ₹399",
    shift: "Crew shift pay arrives",
    rule: "Your spending-rule check",
    hoodie: "Hoodie delivery",
    prints: "Prints arrive",
  };
  s.q
    .filter(
      (e) =>
        e.d >= s.vd &&
        e.d <= s.vd + 2 &&
        KN[e.k] &&
        !(e.k === "rentDue" && (s.rent.paid || !s.rent.owed)),
    )
    .slice(0, 3)
    .forEach((e) => out.push(`${KN[e.k]} · Day ${e.d}, ${G.clock(e.d, e.m)}`));
  return [...new Set(out)];
}
function morningCheck() {
  const s = S(),
    r = run();
  if (!s.ep || r.checked === s.vd) return false;
  const due = dueSoon(s);
  if (!due.length) return false;
  r.checked = s.vd;
  $("#splash").hidden = true;
  const t0 = performance.now();
  SND.sfx("notif");
  openSheet(
    `<div class="mc-h">${IC.bank}<b>Morning check · Day ${s.vd}</b></div><div class="bigamt">${inr(s.bal)}</div><p class="hint">in your account</p><h4 class="mc-t">Coming up</h4><ul class="todo">${due.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><div class="btns"><button class="ghost" data-nb type="button">Open my notebook</button><button class="go" data-ok type="button">Got it</button></div>`,
    (el) => {
      const done = (nb) => {
        emit("morning_check", {
          payload: {
            day: s.vd,
            balance: s.bal,
            items_due: due.length,
            opened_notebook: nb,
            ms_open: Math.round(performance.now() - t0),
          },
        });
        closeSheet();
        if (nb) openNB();
        else play();
      };
      el.querySelector("[data-ok]").onclick = () => done(false);
      el.querySelector("[data-nb]").onclick = () => done(true);
    },
  );
  return true;
}
function epRecap(next) {
  const s = S(),
    r = run(),
    st = r.ep || { ep: 1, bal: 25000, n: 0 };
  const led = s.ledger.slice(st.n);
  const out = led.filter((x) => x.a < 0).reduce((a, x) => a - x.a, 0),
    inn = led.filter((x) => x.a > 0).reduce((a, x) => a + x.a, 0);
  const big = led.filter((x) => x.a < 0).sort((a, b) => a.a - b.a)[0];
  r.ep = { ep: next, bal: s.bal, n: s.ledger.length };
  const t0 = performance.now();
  const Q = [
    ["fine", "I'd do the same again"],
    ["less", "I'd spend less"],
    ["check", "I'd check things before paying"],
    ["plan", "I'd plan ahead more"],
  ];
  showCard(
    `<div class="epc"><small>Episode ${next - 1} recap</small><h2>${inr(st.bal)} → ${inr(s.bal)}</h2><div class="prev"><ul><li>Spent ${inr(out)}${big ? ` · biggest: ${esc(big.t)} ${inr(-big.a)}` : ""}</li><li>Received ${inr(inn)}</li>${todos(s).length ? `<li>Still to do: ${esc(todos(s)[0])}</li>` : ""}</ul></div><div class="goal"><b>Looking back at this episode</b><span>Pick the one that fits best. There's no right answer.</span></div><div class="opts rc">${Q.map(([k, t]) => `<button class="op" data-r="${k}" type="button"><span>${esc(t)}</span></button>`).join("")}</div></div>`,
    (c) => {
      c.querySelectorAll("[data-r]").forEach(
        (b) =>
          (b.onclick = () => {
            SND.sfx("tap");
            emit("episode_reflection", {
              payload: {
                episode: next - 1,
                answer: b.dataset.r,
                spent: out,
                received: inn,
                balance: s.bal,
                ms: Math.round(performance.now() - t0),
              },
            });
            showEpisode(next);
          }),
      );
      c.querySelector("[data-r]").focus();
    },
  );
}

/* ================= the player's turn ================= */
function clearGate() {
  $("#notif").hidden = true;
  world.querySelectorAll(".spot.gate").forEach((e) => e.remove());
  panel.hidden = true;
  ctl.innerHTML = "";
  stage.classList.remove("idle", "turn");
}
function awaitPlayer(n) {
  const s = S();
  clearTimeout(timer);
  clearGate();
  hideBubble();
  setSpeaker("");
  mode = "gate";
  relaxAll(null);
  CP.gateAt = performance.now();
  CP.walk0 = run().walk;
  stage.classList.add("idle", "turn");
  const g = GATE[s.node],
    app = APP[s.node];
  if (!n.lines && !n.at && !n.head) {
    showPanel(n);
    return;
  }
  const mk = (x, y, label, actor) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "spot gate";
    b.style.left = x + "%";
    b.style.top = y + "%";
    b.dataset.label = label;
    if (actor) b.dataset.actor = actor;
    b.innerHTML = `<i></i><span>${esc(label)}</span>`;
    b.onclick = (e) => {
      e.stopPropagation();
      if (!canMove()) return;
      SND.sfx("tap");
      walkTo(x + (x > meX ? -5 : 5), () => showPanel(n));
    };
    world.appendChild(b);
    SND.sfx("note");
    const far = Math.abs(x - meX) > 9;
    cine(
      `${esc(label)}<small>${far ? "Walk over: hold the arrows, use ← →, or tap the floor" : "You're right here. Press the button"}</small>`,
      "hint",
    );
  };
  if (g) {
    mk(g.x, g.y, g.label);
    return;
  }
  if (!app && !n.ui) {
    let who = null;
    for (let i = s.shown - 1; i >= 0 && !who; i--) {
      const e = s.chat[i];
      if (e.k === "msg") {
        const id = onStage(e.a);
        if (id && (s.vcast || []).includes(id)) who = id;
      }
      if (e.k === "set" && e.a.clear) break;
    }
    if (!who && (s.vcast || []).length) who = s.vcast[s.vcast.length - 1];
    const el = who && world.querySelector(`.actor[data-id="${who}"]`);
    if (el) {
      const x = parseFloat(el.style.left);
      mk(x, A.CH[who].small ? 57 : 46, `Answer ${A.CH[who].n}`, who);
      return;
    }
    showPanel(n);
    return;
  }
  if (app || n.ui) {
    const q = val(n.q, s);
    $("#notif").innerHTML =
      `<div class="nt-h">${IC.bank}<b>${esc(app || "Your phone")}</b><span>now</span></div><p>${esc(q || "Something needs your attention.")}</p><button class="go" type="button" id="ntOpen">Open</button>`;
    $("#notif").hidden = false;
    SND.sfx("notif");
    $("#ntOpen").onclick = (e) => {
      e.stopPropagation();
      showPanel(n);
    };
    return;
  }
  showPanel(n);
}
function finishChoice(n, c) {
  const s = S();
  if (n.after) n.after(s);
  const label = val(c.t, s);
  const speak = !APP[s.node] && !n.ui && !(c.cost && val(c.cost, s) > 0);
  if (c.t && label !== "Continue") G.push("me", label, null, speak ? 0 : 1);
  if (c.do) c.do(s);
  chose(n, c); // after the effects, so the facts it reports are the state the scoring conditions read
  if (c.say) {
    for (const [sp, tx] of c.say) {
      if (sp === "-") G.push("scene", tx);
      else if (sp === "$") G.push("bank", tx);
      else G.push("msg", sp, tx);
    }
  }
  if (s.f.plan && s.f.plan.mode === "track" && c.cost && val(c.cost, s) > 0)
    G.push("sys", `Spent ${inr(val(c.cost, s))} · balance ${inr(s.bal)}`);
  clearGate();
  if (c.stay) {
    G.save();
    showPanel(n);
    renderHud();
    return;
  }
  enter(val(c.go, s));
}
function choose(n, c) {
  const s = S();
  // a stale button or pay confirmation from a scene the story has left must not pick or charge again
  if (N[s.node] !== n) return;
  const cost = c.cost ? val(c.cost, s) : 0;
  if (cost > 0) {
    confirmPay(cost, val(c.why, s) || val(c.t, s), () => {
      if (N[S().node] !== n) return;
      if (!G.pay(cost, val(c.why, s) || val(c.t, s), c.cat, c.fee)) {
        declined(cost, c);
        return;
      }
      finishChoice(n, c);
    });
  } else finishChoice(n, c);
}
function declined(cost, c) {
  const s = S();
  G.push(
    "bank",
    `Payment declined. You need ${inr(cost)} and have ${inr(s.bal)}.${c && c.decline ? " Pick something you can afford." : ""}`,
  );
  G.save();
  clearGate();
  play();
}
function render() {
  renderBg();
  renderActors();
  renderHud();
  const s = S(),
    n = N[s.node];
  if (s.shown >= s.chat.length && (n.choices || n.ui)) showPanel(n);
}
function hidePanel() {
  panel.hidden = true;
  ctl.innerHTML = "";
}
function panelsHTML(n) {
  const s = S();
  if (!n.panels) return "";
  return `<div class="pan">${n.panels.map((p, i) => `<button class="pn${s.f["p_" + p.id] ? " seen" : ""}" data-p="${i}" type="button">${IC.eye}${esc(p.t)}</button>`).join("")}</div>`;
}
function showPanel(n) {
  const s = S();
  const app = APP[s.node];
  $("#notif").hidden = true;
  world.querySelectorAll(".spot.gate").forEach((e) => e.remove());
  hideCine();
  mode = "choose";
  stage.classList.remove("idle");
  stage.classList.add("turn");
  SND.sfx("open");
  panel.hidden = false;
  panel.className = app || n.ui ? "panel phone" : "panel think";
  $("#appbar").innerHTML =
    app || n.ui
      ? `<span>${esc(app || "Your phone")}</span><span>${inr(s.bal)}</span>`
      : "";
  presentChoices(n);
  if (n.ui && SCR.node !== s.node) {
    SCR.node = s.node;
    SCR.ui = n.ui;
    SCR.f = JSON.parse(JSON.stringify(s.f));
  }
  if (n.ui === "plan") return planner(n);
  if (n.ui) return UI[n.ui](n);
  const vis = n.choices.filter((c) => !c.if || c.if(s));
  const q = val(n.q, s);
  ctl.innerHTML =
    panelsHTML(n) +
    (q ? `<p class="q">${esc(q)}</p>` : "") +
    `<div class="opts">${vis
      .map((c, i) => {
        const cost = c.cost ? val(c.cost, s) : c.cost0 || 0;
        return `<button class="op" data-c="${i}" type="button"><span>${esc(val(c.t, s))}${c.sub ? `<small>${esc(c.sub)}</small>` : ""}</span>${cost ? `<span class="pr">${inr(cost)}</span>` : ""}</button>`;
      })
      .join("")}</div>`;
  ctl.querySelectorAll("[data-p]").forEach(
    (b) =>
      (b.onclick = (e) => {
        e.stopPropagation();
        openPanel(n.panels[+b.dataset.p]);
      }),
  );
  ctl.querySelectorAll("[data-c]").forEach(
    (b) =>
      (b.onclick = (e) => {
        e.stopPropagation();
        SND.sfx("tap");
        choose(n, vis[+b.dataset.c]);
      }),
  );
  const f = ctl.querySelector("button");
  f && f.focus({ preventScroll: true });
}

/* ================= envelope planner (mini-game for the month plan) ================= */
function planner(n) {
  const s = S();
  const sug = s.f.plan.mode === "suggested";
  const B = [
    ["rent", "Rent", sug ? 7500 : 0, "#b3261e"],
    ["food", "Food", sug ? 6000 : 0, "#d98a00"],
    ["travel", "Ticket home", sug ? 3000 : 0, "#3f5f93"],
    ["fun", "Going out", sug ? 3500 : 0, "#c0466b"],
    ["save", "Savings", sug ? 5000 : 0, "#5c7a2e"],
  ];
  const v = Object.fromEntries(B.map((b) => [b[0], b[2]]));
  const draw = () => {
    const used = B.reduce((a, b) => a + v[b[0]], 0),
      left = 25000 - used;
    ctl.innerHTML = `<p class="q">${sug ? "A suggested split. Move money between envelopes." : "Split your ₹25,000 into envelopes."}</p><div class="pool"><span>Not yet planned</span><b class="${left < 0 ? "neg" : ""}">${inr(left)}</b></div><div class="env">${B.map((b) => `<div class="en" style="--c:${b[3]}"><div class="fill" style="height:${Math.min(100, (v[b[0]] / 12000) * 100)}%"></div><b>${b[1]}</b><span>${inr(v[b[0]])}</span><div class="pm"><button type="button" data-k="${b[0]}" data-d="-500" aria-label="Take ₹500 out of ${b[1]}">−</button><button type="button" data-k="${b[0]}" data-d="500" aria-label="Put ₹500 into ${b[1]}">+</button></div></div>`).join("")}</div><p class="hint">Each tap moves ₹500. Rent is ₹7,500, due Day 4.</p><button class="go" id="psave" type="button" ${left < 0 ? "disabled" : ""}>${left < 0 ? "Over budget" : "Seal the envelopes"}</button>`;
    ctl.querySelectorAll("[data-k]").forEach(
      (b) =>
        (b.onclick = (e) => {
          e.stopPropagation();
          SND.sfx("tap");
          const k = b.dataset.k,
            d = +b.dataset.d;
          v[k] = Math.max(0, v[k] + d);
          draw();
        }),
    );
    $("#psave").onclick = (e) => {
      e.stopPropagation();
      if (left < 0) return;
      s.f.plan.alloc = { ...v };
      emit("plan_saved", {
        payload: { mode: s.f.plan.mode, alloc: { ...v }, unplanned: left },
      });
      G.push("me", "Sealed the envelopes.", null, 1);
      G.push(
        "sys",
        `Notebook: plan saved · rent ${inr(v.rent)}, food ${inr(v.food)}, ticket ${inr(v.travel)}, going out ${inr(v.fun)}, savings ${inr(v.save)}`,
      );
      G.tag(
        "PL.allocation",
        s.f.plan.mode === "own"
          ? "made your own spending plan"
          : "used the suggested plan",
      );
      if (v.rent < 7500)
        G.push(
          "scene",
          "Your rent envelope is short of ₹7,500. Something to watch.",
        );
      clearGate();
      enter("e1buf");
    };
  };
  draw();
}
