
/* ================= measurement: every meaningful action becomes one event =================
   Two streams. `events` follows alpha_engine.contracts.events (the allowlist, required payload keys,
   behaviour_events columns) and is what POST /v1/measure/events receives. `telemetry` holds UI-only
   signals (walking, notebook, skips, the story's hint notes) and is never sent. The client never
   scores: it reports what was shown, what was chosen, the facts the scoring conditions read
   (choice_committed.payload.facts) and how timed obligations settled; the server scores.
   Payloads keep the engine's own keys beside the contract's (e.g. panel and panel_id). */
const MEAS={file:"ghar-wapsi",form_id:"ghar-wapsi",content_version:"ghar-wapsi-setB-demo-0.4",schema_version:"1.0.0",source:"test",venue:"app",max:4000};
function rid(){return crypto.randomUUID?crypto.randomUUID():"xxxxxxxx-xxxx-4xxx-8xxx-xxxxxxxxxxxx".replace(/x/g,()=>(Math.random()*16|0).toString(16))}
const SESSION=rid();
const PLAYER=(()=>{try{let p=localStorage.getItem("gw_player");if(!p){p=rid();localStorage.setItem("gw_player",p)}return p}catch(e){return SESSION}})();
function run(){const s=S();if(!s.run){s.run={attempt_id:rid(),seq:0,tseq:0,step:0,started:new Date().toISOString(),walk:0,taps:0,skips:0}}
 if(!s.events)s.events=[];if(!s.telemetry)s.telemetry=[];return s.run}
// engine name -> [contract name, payload]; anything not listed is telemetry
const CONTRACT={
 run_started:p=>["attempt_started",{form_id:MEAS.form_id,content_version:MEAS.content_version,route_seed:0,...p}],
 run_completed:p=>["attempt_completed",{close_reason:"completed",...p}],
 choice_presented:(p,f)=>["scene_rendered",{option_ids_in_display_order:(f.options_rendered||[]).map(o=>o.option_id),obligations_due:(S().q||[]).length,...p}],
 option_chosen:p=>["choice_committed",{ms_since_render:p.ms_to_decide,...p}],
 panel_opened:p=>["panel_opened",{panel_id:p.panel,...p}],
 panel_closed:p=>["panel_closed",{panel_id:p.panel,dwell_ms:p.ms_open,...p}],
 payment_confirmed:(p,f,id)=>["payment_confirmed",{transaction_id:id,currency:"INR",...p}],
 payment_declined:p=>["payment_failed",{reason:"insufficient_balance",...p}],
 money_received:p=>["money_path_updated",{sim_day:S().d,balance_end:p.balance_after,credit_outstanding:0,pots:{},...p}],
 episode_reflection:p=>["self_report_answered",{instrument:"episode_reflection",item_id:"ep"+p.episode,value:p.answer,...p}],
 obligation_settled:p=>["obligation_settled",p]};
function emit(type,f){const s=S(),r=run();f=f||{};const id=rid(),m=CONTRACT[type];let et=type,payload=f.payload||{};
 if(m)[et,payload]=m(payload,f,id);
 const step=et==="scene_rendered"?++r.step:et==="choice_committed"?r.step:(f.step_no!==undefined?f.step_no:null);
 const e={event_id:id,source:MEAS.source,uuid:PLAYER,attempt_id:r.attempt_id,session_id:SESSION,client_seq:m?++r.seq:++r.tseq,event_type:et,
  scene_id:f.scene_id!==undefined?f.scene_id:(s.node||null),option_id:f.option_id||null,step_no:step,sim_day:s.d||null,
  occurred_at:new Date().toISOString(),occurred_at_client:new Date().toISOString(),content_version:MEAS.content_version,schema_version:MEAS.schema_version,venue:MEAS.venue,
  payload,consent_version:null,measurement_version:null,options_rendered:f.options_rendered||null};
 const list=m?s.events:s.telemetry;list.push(e);if(list.length>MEAS.max)list.splice(0,list.length-MEAS.max);
 if(m&&API){clearTimeout(flushT);if(et==="attempt_completed")completeRun();else flushT=setTimeout(()=>flush().catch(()=>{}),800)}return e}
// Sending: contract events go to the API named in ?api=, then the server scores the finished run.
// shortcut: localhost APIs only and an optional sessionStorage "gw_token"; the app hands the game its API and token later.
const API=(()=>{try{const u=new URL(new URLSearchParams(location.search).get("api")||"");return /^(localhost|127\.0\.0\.1)$/.test(u.hostname)?u.origin:null}catch(e){return null}})();
let flushT=0,sending=null;
function apiPost(path,body){const h={"Content-Type":"application/json"};let t=null;try{t=sessionStorage.getItem("gw_token")}catch(e){}if(t)h.Authorization="Bearer "+t;
 return fetch(API+path,{method:"POST",headers:h,body:JSON.stringify(body)}).then(r=>r.json().catch(()=>({})).then(j=>r.ok?j:Promise.reject(new Error(typeof j.detail==="string"?j.detail:JSON.stringify(j.detail||r.status)))))}
// everything after the last acknowledged client_seq, 50 at a time; a resend is stored once (event_id)
function flush(){if(!API)return Promise.resolve();if(sending)return sending;
 sending=(async()=>{try{for(;;){const r=run(),b=(S().events||[]).filter(e=>e.client_seq>(r.sent||0)).slice(0,50);if(!b.length)break;
  const res=await apiPost("/v1/measure/events",{events:b});if((res.rejected||[]).length)console.warn("events rejected",res.rejected);
  r.sent=b[b.length-1].client_seq;G.save()}}finally{sending=null}})();return sending}
// a retry resends every event first (the server stores each event_id once), so lost events get filled in
function completeRun(resend){if(resend)run().sent=0;flush().then(()=>apiPost(`/v1/measure/attempts/${encodeURIComponent(run().attempt_id)}/complete`,{})).then(showProfile,e=>
 openSheet(`<h3>Couldn't score this run</h3><p class="hint">${esc(String(e.message||e).slice(0,200))}</p><div class="btns"><button class="ghost" data-x type="button">Close</button><button class="go" data-retry type="button">Try again</button></div>`,
  el=>{el.querySelector("[data-x]").onclick=closeSheet;el.querySelector("[data-retry]").onclick=()=>{closeSheet();completeRun(true)}}))}
function showProfile(res){const by=(((res||{}).profile||{}).traits||{}).by_trait||{};
 openSheet(`<h3>Your money profile</h3><p class="hint">Worked out on the server from the choices you made.</p>${Object.entries(by).sort().map(([t,v])=>`<div class="kv"><span>${esc(t)}</span><span>${v.score==null?"not enough to say yet":Math.round(v.score)+(v.band?" · "+esc(v.band):"")}</span></div>`).join("")||"<p>Not enough decisions to score yet.</p>"}
 <div class="btns"><button class="go" data-x type="button">Close</button></div>`,el=>{el.querySelector("[data-x]").onclick=closeSheet})}
function optionId(n,c){const i=(n.choices||[]).indexOf(c);return c.id||`o${i}`}
const CP={node:null,at:0,gateAt:0,walk0:0};
function presentChoices(n){const s=S();if(CP.node===s.node)return;CP.node=s.node;CP.at=performance.now();
 const vis=(n.choices||[]).filter(c=>!c.if||c.if(s));
 emit("choice_presented",{options_rendered:vis.map(c=>({option_id:optionId(n,c),label:val(c.t,s),cost:c.cost?val(c.cost,s):0})),
  payload:{question:val(n.q,s)||null,kind:n.ui?`screen:${n.ui}`:APP[s.node]?`app:${APP[s.node]}`:"talk",balance:s.bal,
   walked_tiles:CP.gateAt?+(run().walk-CP.walk0).toFixed(1):0,ms_on_your_turn_before_opening:CP.gateAt?Math.round(performance.now()-CP.gateAt):0}})}
// sent after the option's payment and effects: balance and facts are the state the scoring conditions read
function chose(n,c,extra){const s=S(),oid=optionId(n,c),rt=window.GW_RT;
 emit("option_chosen",{option_id:oid,payload:{option_id:oid,label:val(c.t,s),cost:c.cost?val(c.cost,s):0,ms_to_decide:CP.at?Math.round(performance.now()-CP.at):null,balance:s.bal,
  facts:rt&&rt.facts?rt.facts(s.node,oid):null,...(extra||{})}});CP.node=null;CP.gateAt=0}
// money, scheduled events, settled obligations and the story's hint notes come straight from the engine
window.GW_HOOK=(k,d)=>{
 if(k==="pay")emit("payment_confirmed",{payload:{amount:d.amt,label:d.label,category:d.cat||null,fee:d.fee||0,balance_before:d.b,balance_after:d.a}});
 else if(k==="decline")emit("payment_declined",{payload:{amount:d.amt,label:d.label,category:d.cat||null,balance:d.b}});
 else if(k==="credit")emit("money_received",{payload:{amount:d.amt,label:d.label||null,balance_after:d.a}});
 else if(k==="settle")emit("obligation_settled",{payload:{obligation_id:d.id,status:d.status}});
 else if(k==="tag")emit("tag_observed",{payload:{tag:d.t,note:d.note,hint_only:true}});
 else if(k==="sched")emit("scheduled_event",{payload:{kind:d.k,day:d.d,time:G.clock(d.d,d.m)}})};
function dataSummary(){const s=S(),ev=s.events||[];const by={};ev.forEach(e=>by[e.event_type]=(by[e.event_type]||0)+1);
 const tags={};(s.telemetry||[]).filter(e=>e.event_type==="tag_observed").forEach(e=>{(tags[e.payload.tag]=tags[e.payload.tag]||[]).push(e.payload.note)});
 const choices=ev.filter(e=>e.event_type==="choice_committed");const times=choices.map(e=>e.payload.ms_to_decide).filter(x=>x!=null);
 return {by,tags,choices:choices.length,median_ms:times.length?times.sort((a,b)=>a-b)[Math.floor(times.length/2)]:null}}
function exportBundle(){const s=S(),r=run();return {run:{attempt_id:r.attempt_id,content_version:MEAS.content_version,schema_version:MEAS.schema_version,started_at:r.started,exported_at:new Date().toISOString(),node:s.node,day:s.d,balance:s.bal,ending:s.f.arrival||null},events:s.events||[],telemetry:s.telemetry||[]}}
function openData(){clearTimeout(timer);const s=S(),sm=dataSummary(),ev=(s.events||[]).slice(-60).reverse();
 const fam=t=>({PL:"Planning",VE:"Checking before paying",IC:"Impulse control",RJ:"Risk and credit",FT:"Follow-through",AD:"Adapting"})[t.split(".")[0]]||t;
 openSheet(`<h3>Collected data</h3><p class="hint">What this run would send to the backend: ${(s.events||[]).length} events, ${sm.choices} decisions${sm.median_ms?`, median ${Math.round(sm.median_ms/1000)}s to decide`:""}. Scores are worked out by the server from the option ids; the tag notes below are the story's own hints.</p>
 <div class="dtabs"><button type="button" class="dt on" data-t="sum">Summary</button><button type="button" class="dt" data-t="tags">Micro-tags</button><button type="button" class="dt" data-t="ev">Events</button><button type="button" class="dt" data-t="json">JSON</button></div>
 <div class="dpane" data-p="sum">${Object.entries(sm.by).sort((a,b)=>b[1]-a[1]).map(([k,v])=>`<div class="kv"><span>${esc(k)}</span><span>${v}</span></div>`).join("")||"<p>No events yet.</p>"}</div>
 <div class="dpane" data-p="tags" hidden>${Object.entries(sm.tags).sort().map(([t,ns])=>`<div class="dtag"><b>${esc(t)}</b> <small>${esc(fam(t))}</small><ul>${ns.map(n=>`<li>${esc(n)}</li>`).join("")}</ul></div>`).join("")||"<p>No micro-tags observed yet.</p>"}</div>
 <div class="dpane" data-p="ev" hidden><div class="devs">${ev.map(e=>`<div class="dev"><span class="dn">#${e.client_seq}</span><b>${esc(e.event_type)}</b><span>${esc(e.scene_id||"")}${e.option_id?" · "+esc(e.option_id):""} · Day ${e.sim_day||"-"}</span><code>${esc(JSON.stringify(e.payload).slice(0,160))}</code></div>`).join("")}</div></div>
 <div class="dpane" data-p="json" hidden><textarea readonly class="djson">${esc(JSON.stringify(exportBundle(),null,1))}</textarea></div>
 <div class="btns"><button class="ghost" data-dl type="button">Download JSON</button><button class="go" data-x type="button">Back to the game</button></div>`,el=>{
  el.querySelectorAll(".dt").forEach(b=>b.onclick=()=>{el.querySelectorAll(".dt").forEach(x=>x.classList.toggle("on",x===b));el.querySelectorAll(".dpane").forEach(p=>p.hidden=p.dataset.p!==b.dataset.t)});
  el.querySelector("[data-dl]").onclick=async()=>{const json=JSON.stringify(exportBundle(),null,1),fn=`${MEAS.file}-run-${run().attempt_id.slice(0,8)}.json`;
   try{const d=window.claude&&window.claude.use?await window.claude.use("downloads"):null;if(d){await d.save({filename:fn,data:json});toast("Saved the run's data");return}}catch(err){toast("Download cancelled");return}
   try{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([json],{type:"application/json"}));a.download=fn;document.body.appendChild(a);a.click();a.remove();toast("Downloading the run's data")}catch(err){toast("Download isn't available here: copy it from the JSON tab")}};
  el.querySelector("[data-x]").onclick=()=>{closeSheet();if(mode==="play")play()}})}
