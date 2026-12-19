{
/* ================= Story runtime =================
   Turns a story pack (window.STORY: pure JSON, no code) into the scene graph, money engine and
   lookup tables the game UI plays. Conditions and effects are small JSON objects, never code, so a
   pack can be written by a writer, validated by a script, versioned, and loaded from the backend.

   Condition:  {"var":"feePot","gte":6000} | {"seen":"price"} | {"all":[..]} | {"any":[..]} | {"not":..}
               vars: bal, day, any story var (flags), seen.<panel>; ops: eq ne gt gte lt lte in, or truthy
   Number:     5000 | {"var":"feePot"} | {"sub":[6000,{"var":"feePot"}]} | {"add":[..]} | {"min":[..]}
   Text:       "Balance {inr:bal}, pot {inr:feePot}, day {day}", and {g:words for him|words for her}
   Line:       [speaker, text] or [speaker, text, feeling] with feeling = neutral|happy|worried|surprised|annoyed
   Effect:     {"set":"x","to":N} {"add":"x","by":N} {"pay":N,"label":"..","cat":"ess|non","on_fail":[..]}
               {"credit":N,"label":".."} {"schedule":"eventId"} {"cancel":"eventId"} {"say":[[speaker,text]..]}
               {"tag":"PL.obligation","note":".."} {"if":cond,"then":[..],"else":[..]}
               {"settle":"promise_d3","status":"kept","evidence":[{"tag":"FT.adherence","score":1}]}  (a timed outcome)
   Evidence:   {"tag":"VE.terms","score":1,"if":cond}: "if" is optional; the server evaluates it by replaying
               the run. build.py strips evidence from the player's copy; facts() reports the whole state
*/
const P=window.STORY;
const inr=n=>"₹"+Math.round(n).toLocaleString("en-IN");
const clock=(d,m)=>{const h=Math.floor(m/60),mi=m%60,ap=h>=12?"PM":"AM",hh=((h+11)%12)+1;return `${hh}:${String(mi).padStart(2,"0")} ${ap}`};
const hm=t=>{const [h,m]=String(t||"9:00").split(":").map(Number);return [h,m||0]};
const KEY="gw_pack_"+P.meta.id+"_v1";

/* ---------- state ---------- */
const fresh=()=>({node:P.meta.start_scene,ep:0,d:P.meta.start.day,m:hm(P.meta.start.time)[0]*60+hm(P.meta.start.time)[1],bal:P.meta.start.balance||0,
 f:JSON.parse(JSON.stringify(P.vars||{})),q:[],ledger:[],non:[],ev:{},chat:[],shown:0,done:false});
let S=fresh();
try{const r=localStorage.getItem(KEY);if(r){const o=JSON.parse(r);if(o&&o.node)S=o}}catch(e){}
const save=()=>{try{localStorage.setItem(KEY,JSON.stringify(S))}catch(e){}};
const T=()=>S.d*1440+S.m;
const H=(k,d)=>{try{window.GW_HOOK&&window.GW_HOOK(k,d)}catch(e){console.error(e)}};
const push=(k,a,b,c,x)=>S.chat.push(Object.assign({k,a,b},c?{c}:{},x?{x}:{}));
const tag=(t,note)=>{(S.ev[t]=S.ev[t]||[]).push(note);H("tag",{t,note})};
let flashT=0;
function pay(amt,label,cat){amt=Math.round(amt);if(amt<=0)return true;const b=S.bal;if(S.bal<amt){H("decline",{amt,label,cat,b});return false}
 S.bal-=amt;S.ledger.push({d:S.d,t:label,a:-amt});if(cat==="non")S.non.push({t:T(),a:amt});flashT=1;H("pay",{amt,label,cat,b,a:S.bal});return true}
function credit(amt,label){amt=Math.round(amt);if(amt<=0)return;S.bal+=amt;S.ledger.push({d:S.d,t:label,a:amt});flashT=1;H("credit",{amt,label,a:S.bal})}

/* ---------- expressions ---------- */
function get(k){if(k==="bal")return S.bal;if(k==="day")return S.d;if(k.startsWith("seen."))return !!S.f["p_"+k.slice(5)];if(k==="nonSpent")return S.non.reduce((a,x)=>a+x.a,0);return S.f[k]}
function num(x){if(typeof x==="number")return x;if(x==null)return 0;if(typeof x==="string")return Number(get(x))||0;
 if(x.var!==undefined)return Number(get(x.var))||0;if(x.add)return x.add.reduce((a,y)=>a+num(y),0);if(x.sub)return num(x.sub[0])-x.sub.slice(1).reduce((a,y)=>a+num(y),0);
 if(x.min)return Math.min(...x.min.map(num));if(x.max)return Math.max(...x.max.map(num));if(x.mul)return x.mul.reduce((a,y)=>a*num(y),1);return 0}
function test(c){if(c==null)return true;if(typeof c==="string")return !!get(c);if(c.all)return c.all.every(test);if(c.any)return c.any.some(test);if(c.not)return !test(c.not);
 if(c.seen)return !!S.f["p_"+c.seen];const v=c.var!==undefined?get(c.var):undefined;
 if("eq" in c)return v===c.eq;if("ne" in c)return v!==c.ne;if("gt" in c)return Number(v)>num(c.gt);if("gte" in c)return Number(v)>=num(c.gte);
 if("lt" in c)return Number(v)<num(c.lt);if("lte" in c)return Number(v)<=num(c.lte);if("in" in c)return c.in.includes(v);return !!v}
function text(t){return String(t==null?"":t).replace(/\{g:([^|}]*)\|([^}]*)\}/g,(m,him,her)=>S.f.avatar==="f"?her:him).replace(/\{(inr:)?([a-zA-Z_.0-9]+)\}/g,(m,isInr,k)=>{const v=get(k);return isInr?inr(Number(v)||0):v==null?"":String(v)})}
function say(lines){for(const l of lines||[]){if(!Array.isArray(l)){if(test(l.if))say(l.say);continue}const [sp,tx,ex]=l;const t=text(tx);
 if(sp==="-")push("scene",t);else if(sp==="$")push("bank",t);else if(sp==="*")push("sys",t);else if(sp==="YOU")push("me",t,undefined,0,ex);else push("msg",sp,t,0,ex)}}
function run(effects){for(const e of effects||[]){
 if(e.if!==undefined&&("then" in e||"else" in e)){run(test(e.if)?e.then:e.else);continue}
 if("set" in e)S.f[e.set]=typeof e.to==="object"&&e.to!==null&&!Array.isArray(e.to)?num(e.to):e.to;
 else if("add" in e&&typeof e.add==="string")S.f[e.add]=(Number(S.f[e.add])||0)+num(e.by);
 else if("pay" in e){if(pay(num(e.pay),text(e.label),e.cat))run(e.on_ok);else if(e.on_fail)run(e.on_fail);
  else push("bank",`Payment failed: ${text(e.label)}, ${inr(num(e.pay))}. Balance ${inr(S.bal)}.`)}
 else if("credit" in e)credit(num(e.credit),text(e.label));
 else if("schedule" in e)sched(e.schedule,e.day,e.time);
 else if("cancel" in e)S.q=S.q.filter(x=>x.id!==e.cancel);
 else if("say" in e)say(e.say);
 else if("tag" in e)tag(e.tag,text(e.note))
 else if("settle" in e)H("settle",{id:e.settle,status:e.status||"settled"})}}

/* ---------- facts: the state an option's scoring conditions read, reported with the choice so the
   server can evaluate the story's conditions itself (the client reports facts, never scores) ---------- */
function facts(sid,oid){if(!P.scenes[sid])return null;const vars={bal:S.bal,day:S.d,nonSpent:get("nonSpent")},panels=[];
 for(const [k,v] of Object.entries(S.f)){if(k.startsWith("p_")){if(v)panels.push(k.slice(2))}else vars[k]=v}return {vars,panels}}

/* ---------- scheduler: story events that fire when the clock passes them ---------- */
const EVT=Object.fromEntries((P.schedule||[]).map(e=>[e.id,e]));
function sched(id,day,time){const e=EVT[id];if(!e){console.error("unknown event",id);return}const [h,mi]=hm(time||e.time);S.q.push({id,d:day||e.day,m:h*60+mi});S.q.sort((a,b)=>(a.d*1440+a.m)-(b.d*1440+b.m))}
function runEvent(q){const e=EVT[q.id];if(!e)return;H("sched",{k:q.id,d:q.d,m:q.m});if(test(e.if))run(e.then);else run(e.else)}
function advance(d,h,mi){const target=d*1440+h*60+mi;while(S.q.length&&(S.q[0].d*1440+S.q[0].m)<=target){const e=S.q.shift();S.d=e.d;S.m=e.m;runEvent(e)}if(target>T()){S.d=d;S.m=h*60+mi}}

/* ---------- compile scenes into the node graph the UI plays ---------- */
function route(nx){if(!nx)return null;if(typeof nx==="string")return nx;for(const r of nx){if(test(r.if))return r.go}return null}
const N={},BGMAP={},APP={},REMOTE={},GATEB={},GATEP={},TAGS_AFTER={};
for(const [id,sc] of Object.entries(P.scenes)){
 const n={};if(sc.ep)n.ep=sc.ep;if(sc.day!=null){const [h,mi]=hm(sc.time);n.at=[sc.day,h,mi]}if(sc.head)n.head=sc.head;
 if(sc.lines)n.lines=()=>{const before=S.chat.length;say(sc.lines);const out=S.chat.splice(before).map(e=>e.k==="msg"?[e.a,e.b,e.x]:[{scene:"-",bank:"$",sys:"*",me:"YOU"}[e.k],e.a,e.x]);return out};
 if(sc.on_enter)n.enter=()=>run(sc.on_enter);
 if(sc.question)n.q=()=>text(sc.question);
 if(sc.panels)n.panels=sc.panels.map(p=>({id:p.id,t:p.title,body:()=>text(p.body)}));
 if(sc.choices)n.choices=sc.choices.map(c=>{const o={id:c.id,t:()=>text(c.text),go:()=>route(c.next||sc.next_after_choice),do:()=>{run(c.effects);(c.tags||[]).forEach(t=>{if(test(t.if))tag(t.tag,text(t.note))});(sc.tags_after||[]).forEach(t=>{if(test(t.if))tag(t.tag,text(t.note))})}};
  if(c.sub)o.sub=c.sub;if(c.cost!=null){o.cost=()=>num(c.cost);o.cat=c.cat||"ess";o.why=c.label||c.text;o.decline=true}if(c.if)o.if=()=>test(c.if);return o});
 if(sc.ui)n.ui=sc.ui;
 if(sc.next&&!sc.choices)n.next=()=>route(sc.next);
 if(sc.room)BGMAP[id]=sc.room;
 const g=sc.gate;if(g){if(g.type==="object")GATEB[id]={id:g.object,label:g.label};else if(g.type==="phone")APP[id]=g.app;else if(g.type==="person")GATEP[id]={who:g.who,label:g.label}}
 if(sc.remote)REMOTE[id]=sc.remote;
 N[id]=n}
N.credits={ui:"credits"};

window.GW_N=N;
window.GW={get S(){return S},inr,push,note:t=>push("sys",t),bank:t=>push("bank",t),tag,pay,credit,advance,save,clock,
 sched:(id,d,t)=>sched(id,d,t),flash(){const v=flashT;flashT=0;return v},reset(){S=fresh();try{localStorage.removeItem(KEY)}catch(e){}(P.meta.start.schedule||[]).forEach(id=>sched(id))}};
if(!S.started&&!S.q.length)(P.meta.start.schedule||[]).forEach(id=>sched(id));
window.GW_RT={P,N,BGMAP,APP,REMOTE,GATEB,GATEP,test,text,num,get,EVT,facts};
}
