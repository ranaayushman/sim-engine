"""Build one playable sim per story: engine/stories/<name>.json -> engine/builds/<name>.html
usage: python3 engine/tools/build.py              (every story)
       python3 engine/tools/build.py pehli_kamaai (one story; a path to a .json also works)
Characters come from engine/characters/, backgrounds from engine/backgrounds/ (see pack.py), the game
itself from engine/core/. The Ghar-Wapsi-specific UI pieces of core/world (title, cast card, notebook,
credits, countdown, NPC lines, room texts, gates) are swapped for versions driven by the story."""
import base64, glob, json, mimetypes, os, re, sys
import pack as packlib
CORE = os.path.join(packlib.ENGINE, 'core')
WORLD = os.path.join(CORE, 'world')
read = lambda *p: open(os.path.join(*p)).read()

# The world's JS may be hand-minified or run through a formatter, so patches match code ignoring
# whitespace, semicolons, commas and brackets around a lone arrow-function parameter.
SEP = r'[\s;,]*'
def fuzzy(a):
    toks, i = [], 0
    while i < len(a):
        m = re.match(r'([A-Za-z_$][\w$]*)=>', a[i:])
        if m and (i == 0 or not re.match(r'[\w$)\].]', a[i - 1])):
            toks += [r'\(?'] + [re.escape(c) for c in m.group(1)] + [r'\)?', '=', '>']; i += m.end(); continue
        if not a[i].isspace() and a[i] not in ';,': toks.append(re.escape(a[i]))
        i += 1
    tail = re.search(r'[;,]*$', a.rstrip()).group(0)  # keep a patch's own trailing ; or , in the match
    return SEP.join(toks) + ''.join(r'\s*' + re.escape(c) + '?' for c in tail)

def sub(s, a, b):
    m = re.search(fuzzy(a), s)
    assert m, 'core/world changed, patch no longer fits: ' + a[:80]
    return s[:m.start()] + b + s[m.end():]

def replace_func(src, name, code):
    m = re.search(r'\nfunction\s+' + name + r'\s*\(', src)
    assert m, 'core/world changed, no function ' + name
    i = m.start() + 1
    if src[i:src.index('\n', i)].rstrip().endswith('{'):  # formatted: ends at the next "}" in column 0
        j = src.index('\n}', i) + 2
    else:  # one-line function: ends where the next top-level statement starts
        j = min(k for k in (src.find('\nfunction ', i + 1), src.find('\n/*', i + 1), src.find('\nconst ', i + 1), src.find('\nlet ', i + 1), src.find('\nwindow.', i + 1), src.find('\ndocument.', i + 1), src.find('\n$(', i + 1)) if k > 0)
    return src[:i] + code.strip() + src[j:]

def asset(f):
    mime = mimetypes.guess_type(f)[0] or 'image/png'
    return 'data:%s;base64,%s' % (mime, base64.b64encode(open(f, 'rb').read()).decode())

def build(name):
    pack = packlib.load(name)
    strip_scoring(pack)
    # custom art, baked into the page as data URIs; the story itself keeps no file paths
    ASSETS = {'chars': {}, 'rooms': {}}
    for c in pack['cast']:
        if c.get('art'):
            ASSETS['chars'][c['id']] = {'m': {k: asset(v) for k, v in c['art'].items()},
                                        'f': {k: asset(v) for k, v in (c.get('art_f') or c['art']).items()}}
        c.pop('art', None); c.pop('art_f', None)
    for rn, ra in pack['room_art'].items():
        if 'image' in ra: ASSETS['rooms'][rn] = {k: asset(v) for k, v in ra.pop('image').items()}

    # ---------- head: lookups the UI expects, built from the pack ----------
    gw_head = read(WORLD, 'ui_head.js')
    ic = re.search(r'const\s+IC\s*=.*?(?=const\s+COL\s*=)', gw_head, re.S).group(0)
    tod = re.search(r'const\s+tod\s*=.*?\};', gw_head, re.S).group(0)
    head = '{\n' + '''const N=window.GW_N,G=window.GW,A=window.ART,RT=window.GW_RT,PACK=RT.P,rentLeft=()=>0;
    const $=s=>document.querySelector(s);
    const inr=n=>"₹"+Math.round(n).toLocaleString("en-IN");
    const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
    const val=(x,s)=>typeof x==="function"?x(s):x;
    function S(){return G.S}
    ''' + ic + '''
    const COL=Object.fromEntries(PACK.cast.map(c=>[c.speaker,c.color||"#2a1820"]));
    const STAGE=Object.fromEntries(PACK.cast.filter(c=>c.id!=="you").map(c=>[c.speaker,c.id]));
    const ALWAYS_REMOTE=new Set(PACK.cast.filter(c=>c.remote).map(c=>c.speaker));
    const EP=Object.fromEntries(PACK.episodes.map(e=>[e.n,[e.title,e.tagline,e.previously||[],e.goal]]));
    const CAST=PACK.cast.map(c=>[c.id,c.name,c.bio]);
    const castRows=()=>PACK.cast.map(c=>[c.id,RT.text(c.name),RT.text(c.bio)]);  // names may hold {g:him|her}
    const REMOTE=RT.REMOTE,BGMAP=RT.BGMAP,APP=RT.APP;
    ''' + tod + '''
    const UI={credits:()=>renderCredits(S())};
    '''

    # ---------- art: portraits for any cast member, from their look ----------
    art = read(WORLD, 'art.js')
    art = sub(art, 'window.ART={charSVG,bgSVG,CH};', '''const HAIRF={
     long:h=>[`<path d="M64 128 C56 58 98 44 124 46 C168 48 186 84 178 136 L180 186 C166 184 160 168 158 150 L84 150 C82 170 74 184 60 186Z" fill="${h}"/>`,`<path d="M70 116 C72 70 104 56 128 58 C154 60 170 78 172 104 C150 100 126 86 112 70 C104 90 88 104 70 116Z" fill="${h}"/>`],
     bun:h=>[`<circle cx="120" cy="54" r="26" fill="${h}"/>`,`<path d="M72 112 C76 78 98 66 120 66 C142 66 164 78 168 112 C150 92 132 86 120 86 C108 86 90 92 72 112Z" fill="${h}"/>`],
     spiky:h=>["",`<path d="M72 112 L70 78 L84 86 L88 58 L102 74 L112 46 L124 68 L136 44 L144 70 L160 54 L160 80 L174 74 L170 112 C156 92 140 84 120 84 C100 84 84 94 72 112Z" fill="${h}"/>`],
     swoop:h=>["",`<path d="M72 116 C70 74 96 58 122 58 C150 58 172 76 170 116 C160 96 146 88 136 84 C128 96 108 98 92 92 C84 100 78 106 72 116Z" fill="${h}"/>`],
     bob:h=>[`<path d="M66 120 C62 66 96 52 120 52 C146 52 178 66 174 120 L176 168 C164 170 158 160 156 150 L84 150 C82 160 76 170 64 168Z" fill="${h}"/>`,`<path d="M70 118 C70 72 98 58 122 58 C148 58 170 74 170 118 C150 96 120 92 100 80 C92 98 82 108 70 118Z" fill="${h}"/>`],
     pigtails:h=>[`<circle cx="64" cy="110" r="22" fill="${h}"/><circle cx="176" cy="110" r="22" fill="${h}"/>`,`<path d="M70 118 C70 70 98 58 120 58 C146 58 172 72 170 118 C160 102 150 96 146 92 C140 104 128 100 120 94 C112 102 100 104 94 92 C86 100 78 106 70 118Z" fill="${h}"/>`],
     curly:h=>["",Array.from({length:15},(_,i)=>{const a=Math.PI*(0.95+i*0.075);return `<circle cx="${(120+Math.cos(a)*48).toFixed(1)}" cy="${(112+Math.sin(a)*54).toFixed(1)}" r="${15+(i%3)*2}" fill="${h}"/>`}).join("")]};
    function addCharacter(id,name,o){if(CH[id]&&!o.force)return;
     if(o.art){CH[id]={get n(){return window.GW_RT?GW_RT.text(name):name},small:!!o.small,custom:true,svg(){return `<image href="${o.art[CUR_EX]||o.art.neutral}" width="240" height="612"/>`}};return}
     const [bk,fr]=(HAIRF[o.style]||HAIRF.swoop)(o.hair);
     CH[id]={get n(){return window.GW_RT?GW_RT.text(name):name},skin:o.skin,shade:o.shade,small:!!o.small,svg(){const k=this.skin,s=this.shade;return bk+NECK(k,s)+BODY(o.top,o.topD,"#ffffff")+FACE(k,s,{})+fr+(o.glasses?`<g fill="none" stroke="#2a1820" stroke-width="4"><rect x="84" y="108" width="34" height="26" rx="8"/><rect x="122" y="108" width="34" height="26" rx="8"/><path d="M118 118h4"/></g>`:"")}}}
    const roomSVG=(n,t)=>{const r=window.ASSETS.rooms[n];if(!r)return bgSVG(n,t);return `<svg viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><image href="${r[t]||r.day||Object.values(r)[0]}" width="1600" height="900" preserveAspectRatio="xMidYMid slice"/></svg>`};
    window.ART={charSVG,bgSVG:roomSVG,CH,addCharacter};''')
    art = sub(art, '${legs(id)}${c.svg()}', '${c.custom?"":legs(id)}${c.svg()}')

    # ---------- body: world + people + flow ----------
    body = read(WORLD, 'ui_body.js')
    body = sub(body, 'const REM=(s,sp)=>(REMOTE[s.vnode||s.node]||{})[sp];', 'const REM=(s,sp)=>(REMOTE[s.vnode||s.node]||{})[sp]||(ALWAYS_REMOTE.has(sp)?"call":undefined);')
    # decision objects: where each one stands in each room (percent across the room, percent down)
    body = re.sub(r'const\s+GATE\s*=\s*\{[^;]*\};', 'const OBJPOS={bedroom:{laptop:[84,60]},rooftop:{menu:[57,78]},cafe:{counter:[70,66]},shop:{counter:[56,70]},street:{window:[60,52]},kitchen:{counter:[30,56]},living:{laptop:[52,60]}};\nfor(const [r,a] of Object.entries(PACK.room_art||{}))if(a.objects)OBJPOS[r]={...OBJPOS[r],...a.objects};\nconst GATE=Object.fromEntries(Object.entries(RT.GATEB).map(([n,g])=>{const p=(OBJPOS[RT.BGMAP[n]]||{})[g.id];return p?[n,{x:p[0],y:p[1],label:g.label}]:null}).filter(Boolean));', body, count=1)
    # room objects: keep the ones the pack gives words to (and the calendar, which opens the notebook)
    body = sub(body, 'let bgKey="",bgFlip=0,', 'for(const [rn,a] of Object.entries(PACK.room_art||{}))if(a.spots)IDLE[rn]=Object.entries(a.spots).map(([label,[x,y]])=>({x,y,label}));\nfor(const [rn,list] of Object.entries(IDLE)){const texts=(PACK.rooms||{})[rn]||{};IDLE[rn]=list.filter(o=>o.act||(o.label in texts&&texts[o.label]!==null)).map(o=>o.act?o:{...o,say:()=>RT.text(texts[o.label])})}\nlet bgKey="",bgFlip=0,')
    body = sub(body, 'function poke(id){if(mode!=="idle"&&mode!=="gate")return;', 'function poke(id){if(mode!=="idle"&&mode!=="gate")return;const pc=PACK.cast.find(c=>c.id===id);if(pc&&pc.poke){emit("npc_talked",{payload:{npc:id,room:S().vbg||S().bg}});bubbleAt(world.querySelector(`.actor[data-id="${id}"]`),RT.text(pc.name),RT.text(pc.poke),pc.color);clearTimeout(poke.t);poke.t=setTimeout(hideBubble,2400);return}')
    body = sub(body, 'const meId=()=>', 'PACK.cast.forEach(c=>{const a=window.ASSETS.chars[c.id];if(c.id==="you"){if(a){A.addCharacter("you",c.name,{art:a.m,force:true});A.addCharacter("youF",c.name,{art:a.f,force:true})}}else if(a||c.look)A.addCharacter(c.id,c.name,{...c.look,art:a&&a.m,force:true})});\nconst meId=()=>')
    body = sub(body, ' if(!app&&!n.ui){let who=null;', ' const gp=RT.GATEP[s.node];if(gp){const id=STAGE[gp.who];if(id){joinCast(gp.who);const i=(s.vcast||[]).indexOf(id);if(i>=0){mk(SLOTS[i%SLOTS.length],A.CH[id].small?57:46,gp.label||`Talk to ${A.CH[id].n}`,id);return}}}\n if(!app&&!n.ui){let who=null;')
    # countdown and recap money (moving money into a pot isn't spending)
    cd = pack['meta'].get('countdown', {'day': 30, 'label': 'end'})
    body = replace_func(body, 'splash', 'function splash(day,sub){SND.sfx("flip");const el=$("#splash");const C=PACK.meta.countdown||{day:30,label:"the end"};el.innerHTML=`<div class="cal"><small>Day</small><b>${day}</b><span>${C.day-day>0?`${C.day-day} days until ${esc(C.label)}`:esc(C.label)}</span></div>${sub?`<p>${esc(sub)}</p>`:""}`;el.hidden=false;el.classList.remove("pop");void el.offsetWidth;el.classList.add("pop")}')
    body = replace_func(body, 'dueSoon', 'function dueSoon(s){return todos(s).slice(0,4)}')
    body = sub(body, 'led.filter(x=>x.a<0).reduce((a,x)=>a-x.a,0)', 'led.filter(x=>x.a<0&&!/^Moved to/.test(x.t)).reduce((a,x)=>a-x.a,0)')
    body = sub(body, 'const big=led.filter(x=>x.a<0)', 'const big=led.filter(x=>x.a<0&&!/^Moved to/.test(x.t))')

    # ---------- data layer ----------
    data = read(WORLD, 'data.js')
    data = sub(data, 'content_version:"ghar-wapsi-setB-demo-0.4"', 'content_version:PACK.meta.content_version')
    data = sub(data, 'file:"ghar-wapsi",form_id:"ghar-wapsi"', 'file:PACK.meta.id,form_id:PACK.meta.id')
    data = sub(data, 'function exportBundle(){const s=S(),r=run();return {run:{attempt_id:r.attempt_id,', 'function exportBundle(){const s=S(),r=run();return {run:{story:PACK.meta.id,tag_catalog_version:PACK.meta.tag_catalog_version||null,attempt_id:r.attempt_id,')
    data = sub(data, 'ending:s.f.arrival||null', 'ending:(PACK.endings.find(e=>RT.test(e.if))||{}).id||null')

    # ---------- tail: cards, notebook, credits ----------
    tail = read(WORLD, 'ui_tail.js')
    tail = sub(tail, 'CAST.map(', 'castRows().map(')
    tail = sub(tail, 'CAST.slice(1)', 'castRows().slice(1)')
    tail = replace_func(tail, 'nameOf', 'function nameOf(sp){const c=PACK.cast.find(c=>c.speaker===sp);return c?RT.text(c.name):sp.charAt(0)+sp.slice(1).toLowerCase()}')
    tail = replace_func(tail, 'showTitle', 'function showTitle(){showCard(`<div class="ttl"><small>${esc(PACK.meta.brand||"")}</small><h1>${esc(PACK.meta.title)}</h1><p>${esc(PACK.meta.pitch||"")}</p><button class="go" id="tstart" type="button">Start</button></div>`,c=>{c.querySelector("#tstart").onclick=()=>{SND.init();SND.sfx("tap");if(!S().started)showAvatar();else showCast()}})}')
    tail = sub(tail, "You'll get to know them over 26 days.", "You'll get to know them over ${(PACK.meta.countdown||{day:30}).day} days.")

    tail = re.sub(r'<div class="how"><b>How to play</b><span>[^<]*</span></div>', '<div class="how"><b>How to play</b><span>${esc(PACK.meta.how_to_play||"")} On a laptop: the left and right arrows (or A and D) walk, E or Space uses what is next to you, Enter takes you to what needs you, and the right arrow or Space moves conversations on.</span></div>', tail, count=1)
    tail = sub(tail, 'enter("e1a")}else play()', 'enter(PACK.meta.start_scene)}else play()')
    tail = sub(tail, '<small>Episode ${n} of 8</small>', '<small>Episode ${n} of ${Object.keys(EP).length}</small>')
    tail = replace_func(tail, 'todos', 'function todos(s){return (PACK.todos||[]).filter(t=>RT.test(t.if)).map(t=>RT.text(t.text))}')
    tail = sub(tail, '$("#hEp").textContent=ep?`Ep ${s.ep} · ${ep[0]}`:"Ghar Wapsi";', '$("#hEp").textContent=ep?`Ep ${s.ep} · ${ep[0]}`:PACK.meta.title;')
    tail = sub(tail, '${vd<27?` · ${27-vd} days to Diwali`:" · Diwali"}', '${(()=>{const C=PACK.meta.countdown||{day:30,label:"the end"};return vd<C.day?` · ${C.day-vd} days until ${C.label}`:` · ${C.label}`})()}')
    tail = replace_func(tail, 'renderNB', '''function renderNB(){const s=S();const kv=(k,v,c)=>`<div class="kv ${c||""}"><span>${esc(k)}</span><span>${esc(v)}</span></div>`;const t=todos(s);
     const mem=(PACK.memory||[]).map(m=>[m.label,RT.text(m.text)]).filter(x=>x[1]!==""&&x[1]!=="0"&&x[1]!=="₹0");
     $("#nbBody").innerHTML=`<h4>To-do</h4>${t.length?`<ul class="todo">${t.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`:`<p class="nbx">Nothing pending.</p>`}
     <h4>Money</h4>${kv("Balance",inr(s.bal))}${s.ledger.slice(-8).reverse().map(l=>kv(`Day ${l.d} · ${l.t}`,(l.a>0?"+":"−")+inr(Math.abs(l.a)),l.a>0?"pos":"neg")).join("")||`<p class="nbx">No payments yet.</p>`}
     <h4>What the game remembers</h4>${mem.map(x=>kv(x[0],x[1])).join("")}
     <h4>People</h4><div class="mini-cast">${CAST.filter(c=>c[0]!=="you").map(([id,nm,bio])=>`<div title="${esc(bio)}"><div class="mc">${A.charSVG(id)}</div><span>${nm}</span></div>`).join("")}</div>`}''')
    tail = replace_func(tail, 'renderCredits', '''function renderCredits(s){SND.sfx("festive");SND.setMood("home");const end=PACK.endings.find(e=>RT.test(e.if))||PACK.endings[PACK.endings.length-1];
     const spent=s.ledger.filter(x=>x.a<0&&!/^Moved to/.test(x.t)).reduce((a,x)=>a-x.a,0),earned=s.ledger.filter(x=>x.a>0).reduce((a,x)=>a+x.a,0);
     if(!run().done){run().done=true;emit("run_completed",{payload:{ending:end.id,balance:s.bal,spent,received:earned,taps:run().taps,skips:run().skips,walked_tiles:+run().walk.toFixed(1)}})}
     const owed=(PACK.owed||[]).filter(o=>RT.test(o.if)).map(o=>RT.text(o.text));
     const fams=[["Planning","PL"],["Checking before paying","VE"],["Impulse control","IC"],["Risk and credit","RJ"],["Follow-through","FT"],["Adapting","AD"]];
     const sec=(title,pre)=>{const items=Object.entries(s.ev).filter(([k])=>k.startsWith(pre+".")).flatMap(([k,v])=>v);return `<div class="cred"><h5>${title}</h5>${items.length?`<ul>${items.slice(0,7).map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`:`<p class="un">Not observed in this story.</p>`}</div>`};
     showCard(`<div class="credc"><small>After the credits</small><h2>Your money moves</h2><p class="sub">One story. Your decisions. These are observations from what you did, not a verdict.</p>
     <div class="cred hi"><h5>${esc(end.title)}</h5><p>${esc(end.text)}</p><ul><li>Received ${inr(earned)} · spent ${inr(spent)}</li><li>Balance at the end: <b>${inr(s.bal)}</b></li><li>Still owed: ${owed.length?esc(owed.join(", ")):"nothing"}</li></ul></div>
     <div class="credg">${fams.map(([t,p])=>sec(t,p)).join("")}</div>
     <div class="btns"><button class="ghost" id="seeData" type="button">See collected data</button><button class="go" id="again" type="button">Play again</button></div></div>`,c=>{c.querySelector("#again").onclick=restart;c.querySelector("#seeData").onclick=()=>{hideCard();openData();const x=sheet.querySelector("[data-x]");x.onclick=()=>{closeSheet();renderCredits(S())}}})}''')

    # ---------- assemble ----------
    page = read(WORLD, 'page.html')
    page = re.sub(r'<title>[^<]*</title>', '<title>' + pack['meta']['title'] + '</title>', page, count=1)
    runtime = read(CORE, 'runtime.js')
    ui = head + read(CORE, 'emotion.js') + body + data + tail + '\n}'  # closes the block head opens
    js = ('<script>\nwindow.ASSETS=' + json.dumps(ASSETS) + ';\n</script>\n<script>\n' + art + '\n</script>\n<script>\n' + read(WORLD, 'audio.js') + '\n</script>\n'
          '<script>\nwindow.STORY=' + json.dumps(pack, ensure_ascii=False) + ';\n</script>\n'
          '<script>\n' + runtime + '\n</script>\n<script>\n' + ui + '\n</script>')
    out = page.replace('/*SCRIPTS*/', js)
    assert out != page, 'core/world/page.html has no /*SCRIPTS*/ slot'
    os.makedirs(packlib.BUILDS, exist_ok=True)
    dest = os.path.join(packlib.BUILDS, os.path.basename(packlib.story_path(name))[:-5] + '.html')
    open(dest, 'w').write(out)
    print(f'{os.path.relpath(dest)}  ({len(out) // 1024} KB)')


def strip_scoring(x):
    """Scoring rules stay on the server (content/engine_stories); the player's copy carries only story and choices."""
    if isinstance(x, list):
        for y in x: strip_scoring(y)
    elif isinstance(x, dict):
        for k in ('evidence', 'evidence_after'): x.pop(k, None)
        if 'tag' in x and isinstance(x.get('note'), str): x['note'] = re.sub(r'^\[[+-]?\d\]\s*', '', x['note'])
        for y in x.values(): strip_scoring(y)


if __name__ == '__main__':
    for n in sys.argv[1:] or sorted(glob.glob(os.path.join(packlib.STORIES, '*.json'))):
        build(n)
