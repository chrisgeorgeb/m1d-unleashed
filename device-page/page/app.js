// Device page for the Sovol M1D. All data comes from the printer: Moonraker (/websocket), and Sovol's own
// program (port 8888) for the filament of each head. The page keeps nothing itself.
{
const $=q=>document.querySelector(q), $$=q=>document.querySelectorAll(q), ic=n=>`<svg class="i" aria-hidden="true"><use href="#i-${n}"/></svg>`;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v)), esc=x=>String(x==null?'':x).replace(/[&<>"'`]/g,c=>`&#${c.charCodeAt(0)};`), num=v=>typeof v=='number'&&isFinite(v);
const last={};
const html=(q,h)=>{if(last[q]!==h){last[q]=h;$(q).innerHTML=h}};
const text=(q,t,c)=>{const e=$(q);if(e.textContent!==t)e.textContent=t;if(c!==undefined&&e.className!==c)e.className=c};

// ---------- the printer ----------
const HEATER=n=>n?'heater_generic Nozzle_'+n:'extruder';
const NOZFAN=n=>n?'heater_fan Nozzle_fan_'+n:'heater_fan extruder_fan';
const WANTED=['webhooks','print_stats','display_status','virtual_sdcard','toolhead','idle_timeout','gcode_move','heater_bed','nozzle_changer','save_variables','print_start','print_ahead','print_adjust','quick_light','output_pin main_led','auxiliary_feed','gcode_macro _HEAD_LOADED','filament_switch_sensor nozzle_filament_0','gcode_button nozzle_pla','filament_steps','quick_home','phase_correction','test_run','head_torture_test','head_limit_test','fan_generic fan0','fan_generic fan1',...[0,1,2,3,4,5,6].map(n=>NOZFAN(n)),...[0,1,2,3,4,5,6].map(HEATER)];
const FIELDS={toolhead:['homed_axes','axis_maximum','extruder'],gcode_move:['gcode_position','speed_factor','homing_origin'],auxiliary_feed:['switch_states','nozzle_to_channel','prefeeding','active_prefeed_channel'],idle_timeout:['state'],print_start:['stage','steps','bed_shape'],quick_home:['homing'],phase_correction:['job'],test_run:['running','seconds_left','run','tests'],head_torture_test:['running','state','seconds_left','done','count','from','to'],head_limit_test:['running','seconds_left'],virtual_sdcard:['progress','file_size'],save_variables:['variables'],...Object.fromEntries([0,1,2,3,4,5,6].map(n=>[NOZFAN(n),['speed','rpm']]))};
let s={}, online=false, denied=false, ws=null, seq=1, calls={}, readyAt=0, wait=1000;
let info={file:'',data:null}, lastJob=null, jobs=[], cam=null, t0Kept=null, outs=[], emptied=[], noted=0, errors=[], seenTo=0, lastEnd=null, heardAt=0, askedAt=0;

function rpc(method,params,limit=20000){
  return new Promise((ok,no)=>{
    if(!ws||ws.readyState!=1) return no(Error('The printer is not connected.'));
    const id=seq++; calls[id]={ok,no,t:limit?setTimeout(()=>{delete calls[id];no(Error('The printer did not answer.'))},limit):0};
    ws.send(JSON.stringify({jsonrpc:'2.0',method,params:params||{},id}));
  });
}
// The reason from Klipper is inside the text of Moonraker's own error
function reason(e){ const m=String(e&&e.message||e||''), i=/'message': (['"])([\s\S]*?)\1\}?$/.exec(m); return (i?i[2]:m).replace(/\\n/g,' ').replace(/^!+\s*/,'').trim()||'The printer did not answer.' }
async function post(path,body){ const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})}); if(!r.ok) throw Error(((await r.json().catch(()=>({}))).error||{}).message||'The printer did not answer.'); return (await r.json()).result }
const base=location.host, secure=location.protocol=='https:';
function connect(){
  let w; try{ w=new WebSocket((secure?'wss://':'ws://')+base+'/websocket') }catch(e){ return setTimeout(connect,5000) }
  ws=w; const slow=setTimeout(()=>w.close(),8000);
  w.onopen=async()=>{ if(ws!==w) return; clearTimeout(slow); wait=1000; online=true; heardAt=Date.now(); askedAt=0; camera(); renew();
    rpc('server.connection.identify',{client_name:'M1D Device page',version:'1',type:'web',url:location.origin}).catch(()=>{});
    begin(); draw(); };
  w.onmessage=m=>{ if(ws!==w) return; heardAt=Date.now(); let d; try{ d=JSON.parse(m.data) }catch(e){ return }
    if(d.id&&calls[d.id]){ const c=calls[d.id]; delete calls[d.id]; clearTimeout(c.t); return d.error?c.no(Error(d.error.message)):c.ok(d.result) }
    if(d.method=='notify_status_update'){ const x=d.params[0], l=(x.filament_steps||{}).last; merge(x); if(l&&l.head===0&&l.kind=='unload'&&!l.stopped&&!l.problem) setGone(false); if((x.filament_steps||{}).last||(x.auxiliary_feed||{}).switch_states||x['filament_switch_sensor nozzle_filament_0']) [900,3000].forEach(y=>setTimeout(()=>{ if(online&&!denied) readT0() },y)) }
    else if(d.method=='notify_klippy_ready'){ readyAt=Date.now(); begin() }
    else if(d.method=='notify_klippy_disconnected'||d.method=='notify_klippy_shutdown'){ s.webhooks={state:d.method=='notify_klippy_shutdown'?'shutdown':'startup',state_message:''}; setTimeout(begin,1500) }
    else if(d.method=='notify_gcode_response') heard({time:Date.now()/1000,message:d.params[0]});
    else if(d.method=='notify_history_changed') readLast();
    else if(d.method=='notify_webcams_changed') readCam();
    else if(d.method=='notify_filelist_changed'||d.method=='notify_metadata_update') fileNews((d.params||[])[0]||{});
    else return; later(); };
  w.onclose=()=>{ clearTimeout(slow); drop(w) };
}
function drop(w){ if(ws!==w) return; ws=null; online=false; for(const k in calls){ clearTimeout(calls[k].t); calls[k].no(Error('The connection to the printer stopped.')) } calls={}; own={}; camera(); later(); setTimeout(connect,wait); wait=Math.min(wait*2,15000) }
// After the computer slept, or when the network goes away, a connection can look open and bring nothing. Then the page
// would show old values as new ones. So: 8 seconds of silence, one question; 6 more without any answer, a new connection
setInterval(()=>{ if(!online||!ws) return; const now=Date.now(), w=ws; if(heardAt>=askedAt) askedAt=0;
  if(!askedAt){ if(now-heardAt>8000){ askedAt=now; rpc('server.info',{},0).catch(()=>{}) } }
  else if(now-askedAt>6000){ drop(w); try{ w.close() }catch(e){} } },1000);
// A new version on the printer: a page that stays open in the slicer would keep the old one for days. It loads itself again
// when nobody uses it. One try for each version, so that it can never go round in circles
const BUILD=document.documentElement.dataset.build||'dev'; let newer='';
async function renew(){ if(BUILD=='dev') return; try{ const r=await fetch('index.html?now='+Date.now(),{cache:'no-store'}), m=r.ok&&/<html[^>]* data-build="([^"]+)"/.exec(await r.text()); newer=m&&m[1]!==BUILD?m[1]:'' }catch(e){} }
setInterval(()=>{ if(!document.hidden&&online) renew() },300000);
function renewNow(){ if(!newer||dlg.open||view=='files'&&$('#page').scrollTop>0||dragging||own.job||own.homing||own.moved&&Date.now()-own.moved<6000||!frame.hidden||$('#cam').classList.contains('wide')) return;
  try{ if(sessionStorage.getItem('m1d_tried')===newer) return; sessionStorage.setItem('m1d_tried',newer) }catch(e){ return } location.reload() }
// A file came, went or changed: its picture, layers and time can be different under the same name
let newsAt=0;
function fileNews(p){ const path=(p.item||{}).path||p.filename||''; if(path&&path===info.file) info={file:'',data:null}; clearTimeout(newsAt); newsAt=setTimeout(()=>{ if(!online) return; readLast(); if(path) delete metas[path]; if(view=='files') readFiles(); else if(filesOpen&&dlg.open) filesOpen() },800) }
let beginning=0;
async function begin(){
  const me=++beginning;
  try{
    const k=await rpc('server.info'); if(me!=beginning) return;
    if(!k.klippy_connected||k.klippy_state=='startup'){ s={webhooks:{state:'startup'}}; later(); setTimeout(()=>me==beginning&&online&&begin(),2000); return }
    const have=(await rpc('printer.objects.list')).objects, objects={};
    WANTED.forEach(o=>{ if(have.includes(o)) objects[o]=FIELDS[o]||null });
    const r=await rpc('printer.objects.subscribe',{objects}); if(me!=beginning) return;
    denied=false; s=r.status; info={file:'',data:null}; if(s.webhooks&&s.webhooks.state!='ready') setTimeout(()=>me==beginning&&online&&begin(),4000);
    readLast(); readCam(); if(view!='status') PAGES[view]();
    readT0();
    rpc('server.database.get_item',{namespace:'m1d_screen',key:'messages_seen'}).then(r=>+r.value||0).catch(()=>0).then(v=>{ seenTo=Math.max(seenTo,v); return rpc('server.gcode_store',{count:500}) }).then(r=>{ errors=[]; (r.gcode_store||[]).forEach(heard); later() }).catch(()=>{});
  }catch(e){ if(/unauthori[sz]ed/i.test(e.message)) denied=true; if(me==beginning&&online) setTimeout(()=>me==beginning&&online&&begin(),4000) }
  later();
}
// The touchscreen keeps three notes: t0_loaded; unloaded = toolheads whose end still lies at the sensor after an unload;
// head_empty = T1 to T6 for which _HEAD_LOADED still says 1 after an unload. Only the touchscreen writes the last two.
// They change while this page is open, so read them again from time to time.
// The whole list is read, because a missing key is an error in Moonraker's log
function readT0(){ const w=noted; rpc('server.database.get_item',{namespace:'m1d_screen'}).then(r=>{ if(w!=noted) return; const l=r.value||{}, list=x=>Array.isArray(x)?x.map(Number):[]; t0Kept=l.t0_loaded==null?null:l.t0_loaded; seenTo=Math.max(seenTo,+l.messages_seen||0); lastEnd=l.last_end&&typeof l.last_end=='object'?l.last_end:null; outs=list(l.unloaded); if(!outs.includes(0)) setGone(false); emptied=list(l.head_empty); ownTypes=readTypes(l.own_types); firstMakes=(Array.isArray(l.makes_first)?l.makes_first:[]).map(m=>makeNamed(m)).filter(Boolean); later() }).catch(()=>{}) }
setInterval(()=>{ if(online&&!denied&&!document.hidden) readT0() },10000);
document.addEventListener('visibilitychange',()=>{ if(online&&!denied&&!document.hidden) readT0() });
// A load of toolhead 0 counts only after it completed with filament at both sensors. Until then this page shows it as not loaded
// (the note holds the load that it belongs to, so a later load on the touchscreen ends it)
let t0No=false, t0Of=''; try{ t0Of=localStorage.getItem('m1d_t0_no')||''; t0No=!!t0Of }catch(e){}
// Toolhead 0 was pulled out after its unload. The touchscreen's list keeps it during a pause (screen 33), so the page looks at the sensor itself.
// A new unload, or a list without toolhead 0, ends this
let t0Gone=false; try{ t0Gone=localStorage.getItem('m1d_t0_gone')=='1' }catch(e){}
const setGone=x=>{ if(x==t0Gone) return; t0Gone=x; try{ x?localStorage.setItem('m1d_t0_gone','1'):localStorage.removeItem('m1d_t0_gone') }catch(e){} };
const lastSaid=()=>JSON.stringify((s.filament_steps||{}).last||null);
const setNo=x=>{ t0No=x; t0Of=lastSaid(); try{ x?localStorage.setItem('m1d_t0_no',t0Of):localStorage.removeItem('m1d_t0_no') }catch(e){} };
function merge(d){ for(const k in d){ s[k]=Object.assign({},s[k],d[k]) } }
function heard(l){ if(/^!!/.test(String(l.message))){ errors.push({time:l.time,text:String(l.message).replace(/^!+\s*/,'').trim()}); errors=errors.slice(-30) } }
const readLast=()=>rpc('server.history.list',{limit:12,order:'desc'}).then(r=>{jobs=(r.jobs||[]).filter(j=>j.status!='in_progress');lastJob=jobs[0]||null;later()}).catch(()=>{lastJob=null});
let camAt=0, camFail=0;
function readCam(){ rpc('server.webcams.list').then(r=>{ const c=(r.webcams||[]).filter(c=>c.enabled!==false&&c.stream_url)[0]||null; if(JSON.stringify(c)!==JSON.stringify(cam)){ cam=c; camera() } else if(!cam) camera() }).catch(()=>{}) }
function camera(){
  const i=$('#pict'), on=!!cam&&view=='status'&&!document.hidden&&online&&frame.hidden;
  if(!on){ if(i.getAttribute('src')){ i.removeAttribute('src') } i.hidden=true; note(); return }
  let u=cam.stream_url; try{ u=new URL(cam.stream_url,location.origin+'/') ; if(!/^https?:$/.test(u.protocol)) return }catch(e){ return }
  u.searchParams.set('m1d',Date.now()); camAt=Date.now(); i.src=u.href;
  i.style.transform=`${cam.rotation==180?'rotate(180deg)':''} scale(${cam.flip_horizontal?-1:1},${cam.flip_vertical?-1:1})`;
}
function note(){ const i=$('#pict'), t=!online?'':!cam?'No camera found':i.hidden?'The camera does not answer. The page tries again.':''; text('#camNote',t); $('#camNote').hidden=!t }

// ---------- Sovol's own program: filament of each head ----------
// One request reads, one saves. Only filament goes out, never the nozzle size: that would change the printer's settings.
// Not tried on a printer: a save while it prints, so that waits for a pause.
const CAN_SAVE=window.M1D_FILAMENT_SAVE===true;
let fil=null, filWs=null, filId=1, filWait=2000, filSaid={};
function filConnect(){
  let w; try{ w=new WebSocket(`ws://${location.hostname}:${window.M1D_FILAMENT_PORT||8888}/websocket`) }catch(e){ return setTimeout(filConnect,15000) }
  const slow=setTimeout(()=>w.close(),8000);
  w.onopen=()=>{ clearTimeout(slow); filWs=w; filWait=2000; filRead() };
  w.onmessage=m=>{ let d; try{ d=JSON.parse(m.data) }catch(e){ return } const list=perHead(d); if(list){ fil=list; later() } const f=filSaid[d&&d.id]; if(f&&!list){ delete filSaid[d.id]; f(d) } };
  w.onclose=()=>{ clearTimeout(slow); if(filWs===w) filWs=null; later(); setTimeout(filConnect,filWait); filWait=Math.min(filWait*2,30000) };
}
// The answer holds the heads by number, by name (T0) or in order
function perHead(d,deep=0){
  if(!d||typeof d!='object'||deep>4) return null;
  const isHead=h=>h&&typeof h=='object'&&'filament_type' in h, out=[];
  for(const k in d){ if(isHead(d[k])){ const m=/(\d)$/.exec(d[k].head_num!=null?String(d[k].head_num):k); if(m&&+m[1]<7) out[+m[1]]=d[k] } }
  if(out.filter(Boolean).length>=7) return out;
  for(const k in d){ const r=perHead(d[k],deep+1); if(r) return r }
  return null;
}
const filSend=(o,t,method,extra)=>{ const id=filId++; filWs.send(JSON.stringify(Object.assign({version:'1.0',origin:o,type:1,id,timestamp:Math.floor(Date.now()/1000),method,ack_enable:true},extra))); return id };
const filRead=()=>{ if(filWs&&filWs.readyState==1) filSend(8,1,0,{params_type:0}) };
const plain=c=>{ const m=/([0-9a-f]{6})$/i.exec(String(c||'')); return m?m[1].toLowerCase():'' };
async function filSave(n,d){
  if(!filWs||filWs.readyState!=1) throw Error('The filament program of the printer does not answer.');
  filSend(1,1,31,{params_type:2,params:{head_num:String(n),filament_type:d.type,filament_color:d.c,filament_supplier:d.supplier,temperature_min:String(d.temps[0]),temperature_max:String(d.temps[1])}});
  // Show the fact: read it back until the printer has it. Only an answer from after the save counts
  let bad=[], seen=false;
  for(let i=0;i<12;i++){ await pause(i?500:250); const old=fil; filRead(); await pause(200); const h=fil&&fil[n]; if(!h||fil===old) continue; seen=true;
    bad=[[h.filament_type===d.type,'type'],[plain(h.filament_color)===d.c,'colour'],[h.filament_supplier===d.supplier,'make'],[+h.temperature_min===+d.temps[0]&&+h.temperature_max===+d.temps[1],'temperatures']].filter(x=>!x[0]).map(x=>x[1]);
    if(!bad.length) return }
  throw Error(seen?`The printer did not keep: ${bad.join(', ')}.`:'The printer does not answer. Look at the touchscreen for the filament it has.');
}
const pause=ms=>new Promise(r=>setTimeout(r,ms));
const vars=()=>(s.save_variables||{}).variables||{};
const ownMakers=()=>String(vars().head_makers_own||'').split('/').filter(Boolean);
function typeOf(n,h){ const o=String(vars()['head_type_t'+n]||'').split('/'); return o.length==3&&o[0]&&o[1]===h.filament_type&&o[2]===plain(h.filament_color)?o[0]:h.filament_type||'' }
function makerOf(n,h){ const o=String(vars()['head_maker_t'+n]||'').split('/'); return h.filament_supplier==='Generic'&&o.length==3&&o[0]&&o[1]===h.filament_type&&o[2]===plain(h.filament_color)?o[0]:h.filament_supplier||'' }

// ---------- what the page shows, made from what the printer says ----------
let own={};                 // what this page has asked for and waits for: pausing, stopping, homing, job
let before=[], v, n0=0, tubeAt=[], jobAt=0;
const noz0=()=>(s['gcode_button nozzle_pla']||{}).state=='PRESSED';
const short=t=>String(t||'').replace(/^\d+ of \d+: /,'').replace(/,? \d+ ?%$/,'').replace(/^Out of the nozzle, take the filament out by hand$|^Take the filament out by hand$/,'Pull the filament out').replace(/^Heating the bed, cleaning /,'Heating the bed and cleaning ').replace(/^Putting the head in its dock$/,'Docking toolhead').replace(/^Feeding to the head\b/,'Feeding filament').replace(/^Pulling out of the head$/,'Retracting filament').replace(/^Out of the head, winding back$/,'Winding back').replace(/^Changing back to the old head$/,'Fetching the toolhead').replace(/^Pushing filament through\b/,'Extruding').replace(/^Quick bed check\b/,'Quick scan of the bed').replace(/^(Full bed scan|Scanning the bed)$/,'Full scan of the bed').replace(/\bLetting the bed settle\b/,'Bed heat stabilisation').replace(/^Levelling the gantry$/,'Levelling the bed').replace(/^Measuring (?:the height|T0's height)$/,'Measuring the height of toolhead 0').replace(/^Shaping (the )?(filament )?tip\b/,'Extrude and retract').replace(/^Pushing (out )?old filament( out)?/,'Extruding').replace(/^Pushing out/,'Extruding').replace(/^Pulling out of the/,'Retracting from the').replace(/^Pulling back/,'Retracting').replace(/^Cooling (the )?tip\b/,'Cooling the tip').replace(/[:,]? (\d+) of (\d+) ?°C?/,' $1 / $2°').replace(/^(?:Changing|Getting) (?:the )?head$/,'Fetching the toolhead').replace(/^(?:Changing (?:T\d )?to|Picking up|Getting|Fetching) (?:T|toolhead )(\d)$/,'Fetching toolhead $1').replace(/^(?:Fetching|Selecting) toolhead 0$/,'Getting ready').replace(/, feeding$/,'').replace(/\bprint head\b/g,'toolhead').replace(/\bheads\b/g,'toolheads').replace(/\bhead\b/g,'toolhead').replace(/\bfeeder\b/g,'AFS');
// The slicer adds the filament, layer height, time and nozzle to the name. The page shows the time itself
const TAIL=/_[A-Za-z][A-Za-z0-9+-]*_\d+(?:\.\d+)?_((?:\d+[dhms])+)_(?:Single_|Multi_)?Nozzle[\d.]+mm$/, stem=f=>String(f||'').split('/').pop().replace(/\.(gcode|gco|g|3mf)$/i,'');
const nameTime=f=>{ const m=TAIL.exec(stem(f)); return m?[...m[1].matchAll(/(\d+)([dhms])/g)].reduce((a,x)=>a+x[1]*{d:86400,h:3600,m:60,s:1}[x[2]],0):0 };
const nameOf=f=>({'m1d-flow-test':'Flow calibration','m1d-k-test':'K factor calibration'})[stem(f)]||stem(f).replace(TAIL,'').replace(/^Sovol M1D_/,'').replace(/_+/g,' ').trim();
// ---------- a job that is not a print or a load: the touchscreen's words, from the same places ----------
const WORKS=[[/^(Phase correction|Motor noise)/i,'Motor Noise Cancellation'],[/^Homing the filament selector/,'Homing the filament selector'],[/^Homing/,'Homing'],[/^Levell?ing the (gantry|bed)/,'Levelling the bed'],[/^(?:Scanning the bed|Full bed scan)/,'Full scan of the bed'],[/^Quick bed check/,'Quick scan of the bed'],
  [/^Measuring T(\d)/,'Measuring the height of toolhead $1'],[/^(?:Changing to|Selecting) T0/,'Selecting toolhead 0'],[/^(?:Changing (?:T\d )?to|Picking up|Selecting|Getting|Fetching) (?:T|toolhead )(\d)/,'Fetching toolhead $1'],[/^(?:Putting|Docking) T(\d)/,'Docking toolhead $1'],[/^Loading T(\d)/,'Loading toolhead $1'],[/^Unloading T(\d)/,'Unloading toolhead $1'],[/^Checking the head heights/,'Checking the toolhead heights'],[/^Measuring where the heads sit/,'Measuring where the toolheads sit'],[/^Tuning a heater/,'Tuning a heater'],[/^Clearing T(\d) after a clog/,'Clearing the blocked nozzle of toolhead $1'],
  [/^Cleaning T(\d)/,'Cleaning toolhead $1'],[/^Cleaning/,'Cleaning the nozzle'],[/^Heating T(\d)/,'Heating toolhead $1'],[/^Heating the bed/,'Heating the bed'],[/^Heating the (nozzle|head)/,'Heating the toolhead'],[/^Cooling T(\d)/,'Cooling toolhead $1'],[/^Cooling/,'Cooling'],[/^(?:Pushing|Extruding|Feeding)/,'Extruding filament'],[/^(?:Pulling|Retracting|Winding)/,'Retracting filament'],[/^Measuring vibration/,'Input Shaping'],[/^Rendering/,'Making the time-lapse video']];
const TESTS={fans:'Nozzle Fan Speed',noise:'Motor Noise Cancellation',heads:'Toolhead Changes',shake:'Input Shaping',selector:'Filament Selector'};
const SHAPE={home:'Homing',heat:'Heating the bed',settle:'Bed heat stabilisation',level:'Levelling the bed',height:'Measuring the height of toolhead 0',scan:'Full scan of the bed'};
const AXIS={y:'Homing front to back (Y)',x:'Homing left to right (X)',z:'Homing the bed (Z)'};
let shapeOf=null, shapeSeen=false;      // what the command of this bed job asked for: { level, scan }
function readShape(){ rpc('server.gcode_store',{count:1000}).then(r=>{ const l=(r.gcode_store||[]).filter(x=>x.type=='command'&&/^BED_SHAPE\s/i.test(x.message)).pop(), on=k=>!RegExp(k+'=0\\b','i').test(l.message); if(l&&shapeSeen){ shapeOf={level:on('LEVEL'),scan:on('SCAN')}; later() } }).catch(()=>{}) }
// { title, line, share 0 to 1 or -1, left in seconds, step, under, steps }
function workNow(ready,live,job,msg){
  const b=(s.print_start||{}).bed_shape||{};
  if(!ready||!b.active){ shapeSeen=false; shapeOf=null } else if(!shapeSeen){ shapeSeen=true; readShape() }
  if(!ready||live||job) return null;
  const left=x=>num(x)&&x>0?x:null, homing=(s.quick_home||{}).homing||'';
  if(b.active){
    const many=(b.temps||[]).length>1, w=shapeOf, order=Object.keys(SHAPE).filter(k=>(b.temp>0||k!='heat'&&k!='settle')&&(!w||(w.level||k!='level')&&(w.scan||k!='height'&&k!='scan'))), at=order.indexOf(b.stage);
    return {title:many?'Bed Mesh':w?(w.scan?SHAPE.scan:SHAPE.level):b.stage=='height'||b.stage=='scan'?SHAPE.scan:'Measuring the bed',line:b.stopping?'Cancelling':b.stage=='heat'?`Heating the bed ${heat((s.heater_bed||{}).temperature,b.temp)}`:b.stage=='scan'?'Scanning':SHAPE[b.stage]||'Getting ready',share:num(b.share)?b.share:-1,left:left(b.seconds_left),
      step:many?`Temperature ${(b.at||0)+1} of ${b.temps.length}`:at>=0?`Step ${at+1} of ${order.length}`:'',under:b.temp>0?`Bed temperature ${Math.round(b.temp)}°`:'',steps:many||at<0?[]:order.map((k,i)=>({title:k=='height'?'Toolhead 0 height':SHAPE[k],seconds:i<at?'':null}))};
  }
  const run=s.test_run||{}, turn=s.head_torture_test||{}, limit=s.head_limit_test||{}, long=(s.phase_correction||{}).job;
  if(run.running){ const l=run.run||[], i=l.findIndex(x=>x.state=='running'), name=x=>TESTS[x.id]||((run.tests||[]).find(y=>y.id==x.id)||{}).title||'Test'; return {title:'Run several tests',line:i<0?'Getting ready':name(l[i]),share:l.length?Math.max(0,i)/l.length:-1,left:left(run.seconds_left),step:i<0?'':`Test ${i+1} of ${l.length}`,under:'',steps:l.map(x=>({title:name(x),seconds:x.state=='running'||x.state=='waiting'?null:''}))} }
  if(turn.running) return {title:TESTS.heads,line:{homing:'Homing first',checking:'Checking the position'}[turn.state]||(num(turn.from)&&num(turn.to)?`Toolhead ${turn.from} to toolhead ${turn.to}`:'Getting ready'),share:turn.count?turn.done/turn.count:-1,left:left(turn.seconds_left),step:`${turn.done} of ${turn.count} changes`,under:'',steps:[]};
  if(limit.running) return {title:'Toolhead Change Speed',line:'',share:-1,left:left(limit.seconds_left),step:'',under:'',steps:[]};
  if(long) return {title:long.title||'The printer is busy',line:long.stopping?'Cancelling':long.part||long.line||'',share:num(long.share)?long.share:-1,left:left(long.seconds_left),step:long.steps>1?`Part ${long.step} of ${long.steps}`:'',under:'',steps:(long.parts||[]).map((x,i)=>({title:String(x),seconds:i+1<long.step?'':null}))};
  const known=WORKS.map(([r,w])=>{const m=r.exec(msg);return m&&w.replace('$1',m[1])}).find(Boolean);
  // The AFS takes in new filament. It stops before the toolhead
  const f=(s.filament_steps||{}).new_filament, aux=s.auxiliary_feed||{};
  if(f||aux.prefeeding){ const map=aux.nozzle_to_channel||{}, n=f?f.head:Object.keys(map).find(k=>map[k]===aux.active_prefeed_channel); return {title:'New filament'+(n==null?'':' for toolhead '+n),line:f&&f.total>0?`Feeding ${Math.round(f.distance||0)} of ${Math.round(f.total)} mm`:'The AFS pulls it in',share:f&&f.total>0?clamp((f.distance||0)/f.total,0,1):-1,left:null,step:'',under:'',steps:[]} }
  if(homing||own.homing) return {title:'Homing',line:AXIS[homing]||'The printer finds its position',share:-1,left:null,step:'',under:'',steps:[],soft:!homing};
  // No message that is known: what the temperatures show
  if(!known){ const hot=[0,1,2,3,4,5,6].filter(n=>{const h=s[HEATER(n)]||{};return h.target>0&&h.temperature<h.target-5}), b=s.heater_bed||{}, w=hot.length>1?'Heating the toolheads':hot.length?'Heating toolhead '+hot[0]:b.target>0&&b.temperature<b.target-3?'Heating the bed':''; if(w) return {title:w,line:'',share:-1,left:null,step:'',under:'',steps:[],soft:true} }
  if(!known&&Date.now()-jobAt<8000) return {title:'Finishing',line:'',share:-1,left:null,step:'',under:'',steps:[],soft:true};
  return {title:known||'The printer is busy',line:known?'':short(msg),share:-1,left:null,step:'',under:'',steps:[],soft:true};
}
function see(){
  const st=(s.webhooks||{}).state||'', ps=s.print_stats||{}, ready=online&&st=='ready', known=online&&(ready||st=='shutdown'||st=='error');
  const ahead=s.print_ahead&&s.print_ahead.state=='ready'?s.print_ahead:{}, start=s.print_start||{}, fs=s.filament_steps||{}, ds=s.display_status||{};
  const msg=/^Loaded: /.test(ds.message||'')?'':ds.message||'', phase=ps.state, runs=ready&&phase=='printing', held=ready&&phase=='paused';
  const job=ready&&fs.active?fs:null, starting=runs&&(!!start.stage||(!s.print_start&&!(ps.filament_used>0)));
  const nc=(s.nozzle_changer||{}).current_nozzle_id, sel=(s.toolhead||{}).extruder=='extruder'||!s.toolhead?0:num(nc)?nc:-1;
  const o={ready,known,st,runs,held,live:runs||held,job,starting,msg,ps,start,ahead,sel,finishing:runs&&msg=='Finishing the print'};
  o.p=!online?'off':st=='shutdown'||st=='error'?'halt':!ready?'boot':held?'pause':starting?'start':runs?'print':phase=='complete'?'done':phase=='cancelled'?'ended':phase=='error'?'error':'ready';
  if(!o.live){ own.pausing=own.resuming=own.stopping=0 } if(held) own.pausing=0; if(runs) own.resuming=0;
  if(job){ if(own.job&&job.kind) own.job=null; jobAt=Date.now() }else if(peak.key) peak={key:'',at:0,pc:0};
  o.homed=/x/.test((s.toolhead||{}).homed_axes||'')&&/y/.test(s.toolhead.homed_axes)&&/z/.test(s.toolhead.homed_axes);
  // Something moves the printer that this page did not start
  // A bed job can wait for heat for minutes without a move, so its own word counts first
  const w=own.job?null:workNow(ready,o.live,job,msg);
  o.stirs=held&&!job&&!own.homing&&!own.job&&!own.pausing&&!own.resuming&&!(own.moved&&Date.now()-own.moved<6000)&&(s.idle_timeout||{}).state=='Printing';      // a paused print where something still moves
  o.busy=o.stirs||!!w&&!w.soft||ready&&!o.live&&!job&&!own.homing&&!own.job&&!(own.moved&&Date.now()-own.moved<6000)&&(s.idle_timeout||{}).state=='Printing';
  o.work=w&&(o.busy||own.homing)?w:null;
  // Why a button is grey, in the touchscreen's words
  const does=job||own.job, kind=job&&job.kind||own.job&&own.job.kind, at=job?job.head:own.job?own.job.n:null, doing=does?`${{unload:'Unloading',load:'Loading'}[kind]||'Filament of'} toolhead${at==null?'s':' '+at}`:own.homing?'Homing':o.work&&o.work.title!='The printer is busy'?o.work.title:'';
  o.lock=!online?'The printer is not connected.':!ready?'The printer is not ready. Wait until it is ready.':runs?'Pause the print first.':does||own.homing||o.busy?`The printer is busy${doing?': '+doing:''}. Wait until it is finished.`:'';
  o.free=ready&&!runs&&!job&&!own.homing&&!own.job&&!o.busy;
  // heads. state: 0 empty, 1 not loaded, 2 loaded, 3 the feeder ran empty, 4 not known (shown without a word).
  // unsure: there is filament but nothing proves a load. It shows as not loaded, and can load or unload
  const seen=s['gcode_macro _HEAD_LOADED']||{}, feed=s.auxiliary_feed||{}, truth=fs.at_nozzle||[], settle=Date.now()-readyAt<15000;
  const loose=fs.loose, ends=(fs.options||[]).some(x=>x.id=='end'&&x.value=='out'), guesses=fs.version>=12, isLoose=n=>Array.isArray(loose)&&(loose[n]===true||loose.some(x=>x===n));
  if(known&&!runs&&outs.includes(0)&&(s['filament_switch_sensor nozzle_filament_0']||{}).filament_detected===false) setGone(true);
  const out0=outs.includes(0)&&!t0Gone;
  const nc1=s.nozzle_changer||{}; o.carried=known&&nc1.has_nozzle_attached!==false&&num(nc)&&nc>0?nc:-1;
  o.guesses=guesses;
  o.heads=[0,1,2,3,4,5,6].map(n=>{
    const f=fil&&fil[n]||{}, t=s[HEATER(n)]||{}; let state, inside=false, push=false, there, unsure=false, piece=false, endIn=false;
    if(!n){ const inlet=(s['filament_switch_sensor nozzle_filament_0']||{}).filament_detected, noz=(s['gcode_button nozzle_pla']||{}).state=='PRESSED';
      state=inlet==null?4:inlet?(noz?((guesses?(out0||isLoose(0))&&truth[0]!==true:t0No||out0||isLoose(0))?1:truth[0]===true?2:truth[0]===false?1:seen.t0_fed==null||seen.t0_fed===1||t0Kept===true?2:t0Kept===false?1:4):1):noz?3:0;
      if(state==3&&!o.live&&seen.t0_fed===0){ state=0; piece=true }      // pulled out after an unload, but the sensor in the head still sees something
      there=!!inlet&&noz; endIn=known&&guesses&&state==1&&noz&&(outs.includes(0)||isLoose(0)); inside=(state==1||state==4)&&there;
    }else{ const fed=!!(feed.switch_states||[])[((feed.nozzle_to_channel||{})[n]||n)-1], at=emptied.includes(n)&&seen['t'+n]===1?0:seen['t'+n];
      state=at===1?(fed?(truth[n]===false?1:2):3):at===0?(fed?1:0):4; inside=(state==1||state==4)&&at===1; there=fed }
    if(!known) state=4;
    if(before[n]!=null&&(!known||settle)&&(state==4||state==0||state==3)) state=before[n]; else if(state!=4) before[n]=state;
    if(state==4&&known&&!settle&&there){ state=1; unsure=true }
    // Unloaded, but the end still lies at the sensor. Load and unload wait until a person pulls it out
    const free=known&&state==1&&there&&!(job&&job.head===n)&&(n?(Array.isArray(loose)?isLoose(n):outs.includes(n)&&ends):!guesses&&(out0||isLoose(0)));
    if(free) inside=unsure=false;
    // Filament on its way through the tube. Load and unload wait for it, 20 seconds at most without movement
    const tb=n&&known&&state==1&&!free?(fs.tube||[])[n]||null:null; if(tb){ inside=false; const k=tb.state+(tb.distance||0); if(!tubeAt[n]||tubeAt[n].k!==k) tubeAt[n]={k,t:Date.now()} }
    const takes=!!tb&&['waiting','moving','back'].includes(tb.state)&&Date.now()-tubeAt[n].t<20000;
    if(!n) push=state==1&&!free&&!(guesses&&noz0());      // toolhead 0 has no feeder: a person pushes the filament in before each load
    return {n,state,inside,unsure,loose:free,piece:piece&&known,push:push&&known,endIn,tube:tb,takes,fan:(s[NOZFAN(n)]||{}).speed,now:num(t.temperature)?t.temperature:null,to:t.target||0,c:'#'+(plain(f.filament_color)||'8b949d'),told:!!f.filament_type,type:typeOf(n,f),kind:f.filament_type||'',maker:f.filament_type?makerOf(n,f):'',supplier:f.filament_supplier||'',max:+f.temperature_max?((s.filament_steps||{}).own_temps===true&&ownType(typeOf(n,f))||{}).heat||+f.temperature_max:0,
      left:!((state==0||state==3)&&!tb)&&s.print_ahead&&num((s.print_ahead.spools||[])[n])?s.print_ahead.spools[n]:null,weight:s.print_ahead&&num((s.print_ahead.spools||[])[n])?s.print_ahead.spools[n]:null,needs:ahead.needs&&num(ahead.needs[n])?ahead.needs[n]:null};
  });
  if(t0No&&known&&!settle&&!own.job&&!job&&(fs.last&&fs.last.head===0&&lastSaid()!=t0Of&&!(fs.last.kind=='load'&&(fs.last.stopped||fs.last.problem))||(s['filament_switch_sensor nozzle_filament_0']||{}).filament_detected===false)) setNo(false);
  o.bed=[num((s.heater_bed||{}).temperature)?s.heater_bed.temperature:null,(s.heater_bed||{}).target||0];
  if(o.p=='print'&&!n0&&o.sel===0&&o.heads[0].inside&&(o.heads[0].unsure||t0No)&&/^Printing/.test(msg)&&ps.filament_used>(t0No?500:50)&&o.heads[0].to>150){ n0=1; noted++; t0Kept=true; setNo(false); rpc('server.database.post_item',{namespace:'m1d_screen',key:'t0_loaded',value:true}).catch(()=>{}).then(()=>{n0=0;noted++;later()}) }
  // the file that prints or printed last
  const file=ps.filename||'';
  if(file&&info.file!==file&&ready){ info={file,data:null}; rpc('server.files.metadata',{filename:file}).then(r=>{if(info.file===file){info.data=r;later()}}).catch(()=>setTimeout(()=>{ if(info.file===file&&!info.data) info={file:'',data:null} },5000)) }
  const m=file&&info.file===file&&info.data||{}, sd=s.virtual_sdcard||{};
  let share=ds.progress; if(!num(share)||share===sd.progress){ const a=m.gcode_start_byte||0,b=m.gcode_end_byte||m.size||0; share=b>a?clamp(((sd.progress||0)*m.size-a)/(b-a),0,1):sd.progress||0 }
  o.pct=o.p=='done'?100:o.live&&!starting?clamp(share*100,0,100):0;
  if(o.live){ const est=m.estimated_time||0,dur=ps.print_duration||0,byS=est?Math.max(0,est-dur):-1,byF=share>.02?dur/share-dur:-1; o.left=num(ahead.time_left)?ahead.time_left:byS<0?byF:byF<0?byS:byS*(1-share)+byF*share; if(starting&&!num(ahead.time_left)) o.left=-1 }
  o.layers=ahead.layers||m.layer_count||(ps.info||{}).total_layer||0; o.layer=ahead.layer||(ps.info||{}).current_layer||0;
  if(!o.layer&&!ahead.layers&&m.layer_height&&o.p=='print'){ const z=((s.gcode_move||{}).gcode_position||[])[2]; if(num(z)&&z>0&&z<=(m.object_height||999)+1) o.layer=clamp(Math.round((z-(m.first_layer_height||m.layer_height))/m.layer_height)+1,1,o.layers||99999) }
  o.file=file; o.meta=m;
  // The result of the last print, the same before and after a restart. How far it came is only in the note of the touchscreen
  if(!o.live){ const here=['done','ended','error'].includes(o.p)&&file, j=lastJob&&(!here||lastJob.filename===file)?lastJob:null, f=here?file:j?j.filename:'';
    if(f){ const how=here?o.p:j.status=='completed'?'done':j.status=='cancelled'?'ended':'error', mm=here&&m.layer_count!=null?m:j&&j.metadata||m, k=lastEnd&&lastEnd.file===f&&(!j||Math.abs((lastEnd.at||0)-(j.end_time||0))<120)?lastEnd:null, all=mm.layer_count||0;
      o.last={file:f,meta:mm,how,pct:how=='done'?100:k&&num(k.percent)&&k.percent>=0?k.percent:-1,layer:how=='done'?(all?`Layer ${all} of ${all}`:''):k&&k.layer||'',time:here&&ps.total_duration||j&&j.total_duration||0,end:j&&j.end_time||0,why:how=='error'?(here&&ps.message||k&&k.cause||''):''} } }
  o.light=!!((s['output_pin main_led']||{}).value>0); if(own.light&&Date.now()-own.light.t<4000&&own.light.on!==o.light) o.light=own.light.on;
  o.fan=((s[o.sel===0?'fan_generic fan0':'fan_generic fan1']||{}).speed||0); o.speed=(s.gcode_move||{}).speed_factor||1;
  o.fine=s.print_adjust?{z:s.print_adjust.height||0,most:s.print_adjust.height_limit||.3}:{z:((s.gcode_move||{}).homing_origin||[0,0,0])[2]||0,most:.3};
  o.news=errors.filter(e=>e.time>seenTo).length;
  return o;
}
const picture=(file,m,big=300)=>{ const t=(m.thumbnails||[]).slice().sort((a,b)=>Math.abs(a.width-big)-Math.abs(b.width-big))[0]; if(!t||!t.relative_path) return ''; const dir=file.includes('/')?file.replace(/[^/]*$/,''):''; return '/server/files/gcodes/'+(dir+t.relative_path).split('/').map(encodeURIComponent).join('/')+(m.modified?'?t='+Math.round(m.modified):'') };

// ---------- fixed parts, drawn once ----------
$('#sizes').innerHTML=[1,10,50].map(n=>`<button class="b" data-n="${n}">${n} mm</button>`).join('');
$('#heads').innerHTML=[0,1,2,3,4,5,6].map(n=>`<button class="h" data-n="${n}"><span class="id"><i class="dot"></i>T${n}</span><span class="mat"></span><span class="gr"></span><svg class="sp" viewBox="0 0 64 60" aria-hidden="true"></svg><svg class="path" viewBox="0 0 90 126" preserveAspectRatio="xMidYMax meet" aria-hidden="true" fill="none"></svg><span class="deg"></span><span class="st"></span></button>`).join('');

// ---------- draw ----------
// A button that does not work now looks grey, and a click on it tells why for 3.5 seconds
const grey=why=>why?`aria-disabled="true" data-why="${esc(why)}" title="${esc(why)}"`:'';
const lock=(e,why)=>{ if((e.dataset.why||'')===(why||'')) return; if(why){ e.setAttribute('aria-disabled','true'); e.dataset.why=why; e.title=why }else{ e.removeAttribute('aria-disabled'); delete e.dataset.why; e.removeAttribute('title') } };
let tip=null, tipOff=0;
function tell(b){ if(tip) tip.remove(); tip=document.createElement('div'); tip.className='tip'; tip.setAttribute('role','status'); tip.textContent=b.dataset.why; (dlg.open?dlg:document.body).append(tip);
  const r=b.getBoundingClientRect(), w=tip.offsetWidth, h=tip.offsetHeight; tip.style.left=clamp(r.left+r.width/2-w/2,8,innerWidth-w-8)+'px'; tip.style.top=(r.top>h+16?r.top-h-8:r.bottom+8)+'px'; clearTimeout(tipOff); tipOff=setTimeout(()=>{ tip.remove(); tip=null },3500) }
document.addEventListener('click',e=>{ const b=e.target.closest&&e.target.closest('[aria-disabled=true]'); if(b){ e.stopPropagation(); e.preventDefault(); tell(b) }else if(tip){ tip.remove(); tip=null } },true);
const heat=(now,to)=>{ if(now==null) return '–'; now=Math.round(now); return to&&Math.abs(now-to)>2?`${now} / ${Math.round(to)}°`:`${now}°` };
const warm=(now,to)=>!to||now==null||now>to+2?'':now<to-2?'hot':'ok';
const mins=x=>{const m=Math.round(x/60);return x<60?'Under 1 min':m>=60?`${Math.floor(m/60)} h ${m%60} min`:`${m} min`};
const clockOf=x=>{const d=new Date(x*1000);return `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`};
const when=x=>{ const d=new Date(x*1000); return d.toDateString()==new Date().toDateString()?clockOf(x):d.toLocaleDateString(undefined,{day:'numeric',month:'short'}) };
const clockAt=sec=>{const end=new Date(Date.now()+sec*1000), days=Math.round((new Date(end).setHours(0,0,0,0)-new Date().setHours(0,0,0,0))/864e5); return `${String(end.getHours()).padStart(2,'0')}:${String(end.getMinutes()).padStart(2,'0')}${days?' +'+days:''}`};
const lum=c=>[1,3,5].reduce((a,k,i)=>a+parseInt(c.substr(k,2),16)/255*[.3,.59,.11][i],0);
const lightMode=()=>document.documentElement.dataset.mode=='light', hides=c=>lightMode()?lum(c)>.8:lum(c)<.1;
const spool=(c,full)=>full?`<rect x="15" y="9" width="34" height="42" rx="3" fill="${c}" ${hides(c)?'stroke="var(--frame)" stroke-width="2"':''}/>${[21,28,35,42].map(x=>`<path d="M${x} 9h2v42h-2z" fill="#000" opacity=".2"/>`).join('')}<path d="M15 13h34v6H15z" fill="#fff" opacity=".28"/><rect x="7" y="2" width="9" height="56" rx="4" fill="var(--frame)"/><rect x="48" y="2" width="9" height="56" rx="4" fill="var(--frame)"/>`
 :`<rect x="15" y="23" width="34" height="14" fill="var(--core)"/><rect x="7" y="2" width="9" height="56" rx="4" fill="var(--faded)"/><rect x="48" y="2" width="9" height="56" rx="4" fill="var(--faded)"/>`;
const ATHEAD=['purge','shape','pull','cool','finish','dock'];
function tube(h){
  const n=h.n, on=n==v.sel&&v.ready, y=n?(n==v.carried?12:0):on&&(v.live||!!v.job)?12:0, tint={hot:'var(--hot)',ok:'var(--ok)','':'var(--frame)'}[warm(h.now,h.to)], full=h.state!=0&&(h.state!=4||h.inside);
  const j=v.job&&v.job.head===n?v.job:null, load=j&&j.kind=='load', far=h.state==2||h.state==3||h.inside||(load&&(ATHEAD.includes(j.stage)||j.stage=='feed'));
  const moves=(v.p=='print'&&on&&!v.finishing)||(j&&(['feed','purge','pull','rewind'].includes(j.stage)||j.feeding))||h.takes&&h.tube.state!='waiting', end=!full&&!load?0:h.loose?(n?6:-4):far?92+y:n?26:12;
  return `<path d="M45 -400V${72+y}" stroke="${lum(h.c)<.1&&!lightMode()?'#8b949d':'var(--tube)'}" stroke-width="11"/>`
   +(n?`<path d="M${n==1?14:-14} 22H${n==6?76:104}" stroke="var(--line)" stroke-width="18" shape-rendering="crispEdges"/><circle cx="45" cy="22" r="13" fill="var(--panel)" stroke="var(--frame)" stroke-width="2"/>`:'')
   +`<g class="g" style="transform:translateY(${y}px)">${n?`<path d="M20 56V64M70 56V64M20 56H70" stroke="${on?'var(--line)':'var(--frame)'}" stroke-width="2.5"/>`:''}<rect x="24" y="64" width="42" height="34" rx="6" fill="var(--hollow)" stroke="${on?'var(--ink)':tint}" stroke-width="${on?3:2}"/><path d="M34 98L41 110H49L56 98Z" fill="${tint}"/></g>`
   +(end?`${hides(h.c)?`<path d="M45 ${h.state==3?40:-400}V${end}" stroke="var(--frame)" stroke-width="8"/>`:''}<path d="M45 ${h.state==3?40:-400}V${end}" stroke="${h.c}" stroke-width="5"/><path class="${moves?'flow '+(j&&j.kind=='unload'||h.takes&&h.tube.state=='back'?'up':''):''}" ${moves?'':'opacity="0"'} d="M45 -400V${end}" stroke="${lum(h.c)>.72?'#000':'#fff'}" stroke-opacity=".55" stroke-width="5"/>`:'');
}
// Toolhead 0 is fixed: it is never fetched or put away. No step goes back: an unload shapes the tip two times, and the second
// time belongs to the retraction. Until the printer knows if it is a load or an unload, its list is not complete, so it is not shown
let peak={key:'',at:0,pc:0};
function jobSteps(j){ if(!kindOf(j)||!j.kind) return []; const l=(j.steps||[]).filter(x=>j.head!==0||!['change','dock'].includes(x.id)), key=j.kind+j.head; if(peak.key!==key) peak={key,at:0,pc:0};
  let at=l.findIndex(x=>x.seconds==null); if(at<0) at=l.length-1; peak.at=Math.max(peak.at,at); return l.map((x,i)=>i<peak.at?{...x,seconds:x.seconds==null?0:x.seconds}:x.seconds!=null&&i==peak.at?{...x,seconds:null}:x) }
const kindOf=j=>j.kind||own.job&&own.job.kind||'';
let due=0, tab='', size=10, dragging='', stalled='';
const later=()=>{ if(!due) due=setTimeout(()=>{due=0;draw()},120) };
const filesB=`<button class="b main" data-a="files">${ic('hard-drive')}Files</button>`, againB=`<button class="b" data-a="again">${ic('play')}Print again</button>`;
const againOf=()=>{ const f=v.last?v.last.file:lastJob?lastJob.filename:'', j=jobs.find(x=>x.filename===f); return j&&j.exists===false?'':f };
function draw(){
  v=see(); const {p,job:j}=v;
  if(!tab||tab.auto!==v.runs) tab={auto:v.runs,at:v.live?'adj':'mov'};
  const tint=p=='error'||p=='halt'||p=='off'?'bad':p=='pause'||p=='start'||p=='boot'||j||own.homing||own.job||v.busy?'hot':'ok';
  const state=denied?'No access':p=='off'?'No connection':p=='halt'?'Stopped':p=='boot'?'Starting up':j?({unload:'Unloading',load:'Loading'}[kindOf(j)]||'Busy'):own.job?(own.job.kind=='load'?'Loading':'Unloading'):own.homing?'Homing':own.stopping?'Stopping':own.pausing?'Pausing':own.resuming?'Resuming':v.busy?(v.work&&v.work.title=='Homing'?'Homing':'Busy'):{ready:'Ready',start:'Starting',print:'Printing',pause:'Paused',error:'Error',done:'Complete',ended:'Cancelled'}[p];
  
  const thumb=(f,m)=>{const u=picture(f,m);return u?`<img src="${esc(u)}" alt="The part">`:ic('layers')};
  const steps=j?jobSteps(j):[], at=Math.max(0,steps.findIndex(x=>x.seconds==null));
  let fill=0, long='', plain=false, bar='';
  if(j){
    const h=v.heads[j.head]||v.heads[0], pc=peak.pc=steps.length?Math.max(peak.pc,clamp(Math.floor(100*(at+(j.percent||0)/100)/steps.length),0,99)):0; fill=pc; plain=!steps.length;
    html('#pic',`<svg viewBox="0 0 64 60" width="92">${spool(h.c,true)}</svg>`);
    text('#name',j.head==null?'Filament':`${{unload:'Unload toolhead',load:'Load toolhead'}[kindOf(j)]||'Toolhead'} ${j.head}`); text('#pc',plain?'':pc+'%'); text('#left',num(j.seconds_left)?`${Math.max(5,Math.round(j.seconds_left/5)*5)} s left`:''); text('#fin','');
    text('#what',j.stopping?'Cancelling':short(j.text)||'Working',''); text('#layer',steps.length?`Step ${at+1} of ${steps.length}`:''); text('#next','');
    html('#acts',`<button class="b stop" data-a="cancel" ${grey(j.stopping?'The printer cancels it already.':'')}>${ic('x')}Cancel</button>`);
  }else if(p=='off'||p=='boot'||p=='halt'){
    html('#pic',ic('triangle-alert')); text('#name',denied?'The printer refuses this page':{off:'No connection to the printer',boot:'The printer starts',halt:'The printer has stopped'}[p]); text('#pc','–'); text('#left',''); text('#fin','');
    text('#what',p=='off'?'The page tries again':p=='halt'?'See Details':'Please wait',tint); text('#layer',''); text('#next','');
    html('#acts',p=='halt'?`<button class="b" data-a="why">Details</button>`:'');
  }else if(v.work){
    const w=v.work; fill=w.share>=0?clamp(100*w.share,0,99):0;
    html('#pic',ic(/bed|scan/i.test(w.title)?'layers':w.title=='Homing'?'locate-fixed':/heat/i.test(w.title)?'heater':/toolhead|nozzle|filament/i.test(w.title)?'nozzle':'gauge')); text('#name',w.title); plain=w.share<0; text('#pc',plain?'':Math.floor(fill)+'%');
    text('#left',w.left==null?'':w.left<90?`${Math.max(5,Math.round(w.left/5)*5)} s left`:mins(w.left)+' left'); text('#fin',w.under); text('#what',w.line,'hot'); long=w.line; text('#layer',w.step); text('#next','');
    html('#acts',filesB+(againOf()?againB:''));
  }else if(!v.live){
    const r=v.last, how=r&&r.how, c={done:'ok',ended:'muted',error:'bad'}[how]; plain=!r||r.pct<0; fill=r?Math.max(0,r.pct):0; bar=how=='error'?'bad':how=='done'?'ok':'line';
    html('#pic',r?thumb(r.file,r.meta):ic('layers')); text('#name',r?nameOf(r.file):'No prints yet'); text('#pc',plain?'':Math.floor(r.pct+1e-6)+'%');
    text('#left',r&&r.time?(how=='done'?'Took ':'Ran for ')+mins(r.time).replace('Under','under'):''); text('#fin',r&&r.end?'Ended '+(new Date(r.end*1000).toDateString()==new Date().toDateString()?'at ':when(r.end)+' at ')+clockOf(r.end):'');
    long=!r?'':how=='done'?'Complete':how=='ended'?'Cancelled':'Error'+(r.why?': '+short(r.why):''); text('#what',r?long:'Send a print from Prepare',c||''); text('#layer',r?r.layer:'Or choose a file'); text('#next','');
    html('#acts',filesB+(againOf()?againB:''));
  }else{
    fill=v.pct; html('#pic',thumb(v.file,v.meta)); text('#name',nameOf(v.file)); text('#pc',Math.floor(v.pct+1e-6)+'%');
    const est=v.live&&v.left>=0&&!v.finishing;
    text('#left',v.live?(v.finishing?'Nearly ready':est?mins(v.left)+' left':'Time not known'):''); text('#fin',v.live?(v.held?'Finish time not known':est?'Finishes at '+clockAt(v.left):''):'');
    const st=(v.start.steps||[]), sAt=st.findIndex(x=>x.seconds==null);
    const say=own.stopping?(v.starting?'Stops after the start steps':'Stopping'):own.pausing?'Pausing':own.resuming?'Resuming':{start:short(v.start.stage)||short(v.msg)||'Starting',print:v.finishing?'Finishing the print':/^Printing\b/.test(v.msg)||!v.msg?(v.sel>=0?'Printing with toolhead '+v.sel:'Changing toolhead'):short(v.msg),pause:v.stirs&&v.work&&v.work.title!='The printer is busy'?v.work.title:v.msg&&!/^Printing\b/.test(v.msg)?short(v.msg):'Paused'}[p];
    text('#what',say,tint); long=say;
    text('#layer',p=='start'?(st.length&&sAt>=0?`Step ${sAt+1} of ${st.length}`:''):v.layer&&v.layers?`Layer ${v.layer} of ${v.layers}`:v.layers?v.layers+' layers':'');
    const a=v.ahead; text('#next',p=='print'&&num(a.next_head)&&num(a.next_in)&&a.next_in<3600?`Next: T${a.next_head} in ${a.next_in>90?Math.round(a.next_in/60)+' min':a.next_in+' s'}`:'');
    const off=own.stopping?'The print stops already.':own.pausing?'The printer pauses the print.':own.resuming?'The print continues soon.':'';
    html('#acts',(v.news&&v.held?`<button class="b" data-a="why">Details</button>`:'')+(v.held?`<button class="b main" data-a="resume" ${grey(off)}>${ic('play')}Resume</button>`:p=='print'?`<button class="b main" data-a="pause" ${grey(off||(v.finishing?'The print is nearly ready.':''))}>${ic('pause')}Pause</button>`:'')+`<button class="b stop" data-a="stop" ${grey(own.stopping?off:'')}>${ic('square')}Stop</button>`);
  }
  { const b=$('#acts [data-a=again]'); if(b) lock(b,v.lock) }
  $('#job').classList.toggle('plain',plain);
  html('#more',`<div>${more()}</div>`);
  if($('#what').title!==long) $('#what').title=long;
  $('#fill').style.width=fill+'%'; text('#state',state+((p=='print'||p=='pause')&&!j&&!own.job&&!own.stopping&&!own.pausing&&!own.resuming&&!own.homing&&!v.busy&&view!='status'?' '+Math.floor(fill+1e-6)+'%':''),(p=='ready'||p=='ended')&&tint=='ok'?'muted':tint); $('#fill').style.background=`var(--${bar||tint})`;
  // control
  const n=Math.max(0,v.sel), h=v.heads[n], ok=v.ready;
  text('#bed b',heat(...v.bed),warm(...v.bed)); text('#noz span','Toolhead '+n); text('#noz b',heat(h.now,h.to),warm(h.now,h.to)); for(const e of [$('#bed'),$('#noz')]){ lock(e,!ok?v.lock:v.work&&!v.live||v.stirs?v.lock:''); e.classList.toggle('read',ok&&!!e.dataset.why) }
  // A job holds the printer's commands, so heat off or a new temperature would only come after it
  lock($('#cool'),v.live?'The print needs the heat. Stop the print first.':v.lock||(v.bed[1]||v.heads.some(h=>h.to)?'':'No heater is on.')); $('#light').setAttribute('aria-checked',v.light); lock($('#light'),ok?'':v.lock);
  $('#tA').setAttribute('aria-selected',tab.at=='adj'); $('#tM').setAttribute('aria-selected',tab.at=='mov'); $('#adj').hidden=tab.at!='adj'; $('#mov').hidden=tab.at!='mov';
  slider('speed',Math.round(v.speed*100)); slider('fan',Math.round(v.fan*100)); const wait=!v.runs&&!!v.lock; $('#fan').disabled=!ok||wait; $('#speed').disabled=!v.live;
  text('#zo',(v.fine.z>.0005?'+':v.fine.z<-.0005?'−':'')+Math.abs(v.fine.z).toFixed(2)+' mm'); const most=`${v.fine.most.toFixed(2)} mm is the limit.`, idle=!ok?v.lock:v.live?'':'This works during a print.'; lock($('#zd'),idle||(v.fine.z-.02<-v.fine.most-.0005?most:'')); lock($('#zu'),idle||(v.fine.z+.02>v.fine.most+.0005?most:'')); text('#adjWhy',!ok?'':wait?'The printer is busy':v.live?'':'Speed and height work during a print');
  const can=v.free&&v.homed;
  $$('[data-m]').forEach(e=>lock(e,can?'':v.lock||'Home the axes first.')); lock($('#home'),v.lock||(v.live?'The axes cannot home in a paused print.':'')); $('#home').classList.toggle('main',!v.homed&&v.free&&!v.live);
  const pos=(s.gcode_move||{}).gcode_position||[0,0,0], at3=i=>own.goal&&own.goal[i]!=null?own.goal[i]:pos[i];
  text('#movWhy',!ok?'':v.runs?'Pause the print to move':own.homing?'Homing':v.lock?'The printer is busy':!v.homed?(v.live?'The axes are not homed':'Home the axes first'):`X ${Math.round(at3(0))}\u2003Y ${Math.round(at3(1))}`.replace(/-/g,'\u2212'),'why '+(!v.homed||own.homing?'hot':'muted'));
  text('#gap',v.homed?Math.round(at3(2)*10)/10+' mm':'–');
  $$('#sizes button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.n==size));
  // filament
  text('#filNote',!ok?'':!fil?'Colours not known yet':v.runs?'Pause the print to load or unload':v.heads.some(h=>h.loose)?(l=>l.length>1?'Pull the unloaded filament out':`T${l[0].n} unloaded. Pull the filament out`)(v.heads.filter(h=>h.loose)):v.lock?'The printer is busy':'Click a toolhead to load, unload or edit');
  $$('.h').forEach((e,n)=>{
    const h=v.heads[n], full=h.state!=0&&(h.state!=4||h.inside), put=(q,x,at='innerHTML')=>{const k=n+q;if(last[k]!==x){last[k]=x;e.querySelector(q)[at]=x}};
    const on=n==v.sel&&ok, low=(v.ahead.low||[]).some(x=>(x&&x.head!=null?x.head:x)===n);
    e.classList.toggle('on',on); put('.sp',spool(h.c,full));
    const dot=e.querySelector('.dot'), d='dot'+(h.push||h.loose?' push':h.state==1||h.state==3?' ring':''); if(dot.className!==d) dot.className=d; dot.hidden=!full||h.state==4;
    put('.mat',full?h.type||'\u00a0':'\u00a0','textContent'); put('.gr',h.left==null?'\u00a0':Math.round(h.left)+' g','textContent'); e.querySelector('.gr').classList.toggle('hot',low); put('.path',tube(h));
    const g=e.querySelector('.deg'); put('.deg',heat(h.now,h.to),'textContent'); g.className='deg '+warm(h.now,h.to);
    put('.st',h.takes?({waiting:'Waiting',back:'Going back'}[h.tube.state]||'Feeding'):h.tube&&h.tube.state=='stuck'?'Stuck':low&&v.live?'Low':on?(n?'Selected':'In use'):p=='print'&&n===v.ahead.next_head?'Next':n===v.carried?'On carriage':'','textContent'); e.querySelector('.st').classList.toggle('bad',low&&v.live||!!h.tube&&h.tube.state=='stuck');
    e.setAttribute('aria-label',`Toolhead ${n}, ${h.maker} ${h.type}, ${['empty','not loaded','loaded','AFS empty',''][h.state]}, ${heat(h.now,h.to)}`);
  });
  text('#news',v.news?String(v.news):''); $('#news').hidden=!v.news; if(!tabbed('messages')) html('#bell2',ic('bell')+(v.news?`<span class="count">${v.news}</span>`:'')); $('#bell2').style.width=v.news?'66px':''; lock($('#files2'),online?'':v.lock); if(view=='files') marks(); if(view=='messages') msgsDraw(); if(view=='files'&&online&&!list&&!listWhy) readFiles();
  note(); if(dlg.open&&live) live(); renewNow();
}
// The space below the print in a high window: the steps, the filament of the print, or the last prints
function more(){
  const list=(x,t)=>`<h3>${t}</h3><div class="steps">${x.map((y,i)=>{const now=y.seconds==null&&x.findIndex(z=>z.seconds==null)==i;return `<div class="${now?'now':y.seconds==null?'wait':''}">${y.seconds!=null?ic('check').replace('class="i"','class="i ok"'):'<u></u>'}<span>${esc(short(y.title))}</span><b>${y.seconds==null||y.seconds===''?'':y.seconds>=60?Math.floor(y.seconds/60)+' min '+y.seconds%60+' s':y.seconds?y.seconds+' s':'Skipped'}</b></div>`}).join('')}</div>`;
  if(v.job&&jobSteps(v.job).length) return list(jobSteps(v.job),'Steps');
  if(v.work&&v.work.steps.length) return list(v.work.steps,'Steps');
  if(v.p=='start'&&(v.start.steps||[]).length) return list(v.start.steps,'Print start');
  if(v.live){ const l=v.heads.filter(h=>h.needs>0); return l.length?`<h3>Filament for this print</h3><div class="steps small">${l.map(h=>`<div><i class="dot" style="width:16px;height:16px;background:${h.c};box-shadow:0 0 0 1.5px var(--frame)"></i><span>T${h.n} ${esc(h.type)}</span><b class="${h.left!=null&&h.left<h.needs?'bad':''}">${h.needs<10?Math.round(h.needs*10)/10:Math.round(h.needs)} g${h.left!=null?' of '+Math.round(h.left)+' g':''}</b></div>`).join('')}</div>`:'' }
  if(!v.ready||!jobs.length) return '';
  const seen=new Set, l=jobs.filter(j=>j.exists!==false&&!seen.has(j.filename)&&seen.add(j.filename)).slice(0,8);
  return `<h3>Last prints</h3>${l.map(j=>`<button class="t f" data-f="${esc(j.filename)}" ${grey(v.lock)}>${ic(j.status=='completed'?'check':'x')}<span>${esc(nameOf(j.filename))}</span><b class="time">${mins(j.total_duration||0)}</b><b class="muted">${when(j.start_time)}</b></button>`).join('')}`;
}
// A slider keeps the value of the person until the printer has it, or for four seconds
function slider(id,real){ const e=$('#'+id), w=own[id]; if(dragging==id) return; const x=w&&Date.now()-w.t<4000&&Math.abs(w.v-real)>1?w.v:real; if(+e.value!==x) e.value=x; label(id,x) }
function label(id,x){ text('#'+id+'O',id=='fan'&&!x?'Off':x+'%'); const e=$('#'+id); e.style.setProperty('--at',100*(x-e.min)/(e.max-e.min)+'%'); if(id=='speed') $('#speed').className=x>100?'fast':'' }

// ---------- commands ----------
const gcode=(script,limit=0)=>rpc('printer.gcode.script',{script},limit);
function failed(what){ return e=>{ later(); if(!online) return;      // the page says already that the connection is gone
  open(`${top(what)}<p class="muted" style="overflow-wrap:anywhere">${esc(reason(e))}</p><div class="two"><span></span><button class="b main" data-d="close">OK</button></div>`) } }
const say=(what,p)=>p.then(later,failed(what));
const setHead=(n,t)=>say('The temperature did not change',gcode(`M104 T${n} S${Math.round(t)} MAP=0`));
// All steps go in one script. So the heat goes off at the end, also when this page is closed before that.
// The commands and their order are the ones of Sovol's own screen.
function filamentJob(kind,n){
  const h=v.heads[n]; if(!v.free) return; const t=h.max, held=v.held, guard=(s['gcode_macro _HEAD_LOADED']||{})['again_t'+n]!=null;
  const g=x=>`SET_GCODE_VARIABLE MACRO=_HEAD_LOADED VARIABLE=again_t${n} VALUE=${x}`, c=[];
  if(kind=='load'&&guard) c.push(g('1000000000.0'));
  c.push('_MEMORY_NOZZLE',`_T_INNER T=${n} MAP=0`);
  if(n) c.push(`_AUX_PREHEAT T=${t} N=${n}`,kind=='load'?'_FLEXIBL_LOAD_FILAMENT':'_FLEXIBL_UNLOAD_FILAMENT',`_CLEAR_EXTRUDER_FILAMENT_COOLING N=${n}`);
  else c.push(`_HEATING_NOZZLE T=${t}`,kind=='load'?'_EXTRUDERF_LOAD':'_EXTRUDERF_UNLOAD','_CLEAR_EXTRUDER_COOLING');
  if(kind=='load'&&guard) c.push(g('0.0'));
  if(!held) c.push('TURN_OFF_HEATERS');      // in a pause the bed stays hot, and Sovol's last step puts the old temperature back
  if(!n) setNo(kind=='load');
  const was=lastSaid(); let fault=null;
  own.job={kind,n}; let ended=true; draw();
  gcode(c.join('\n')).catch(e=>{ ended=false;
    // After an error the rest of the script did not run
    if(online) gcode([...(kind=='load'&&guard?[g('0.0')]:[]),held?`M104 T${n} S0 MAP=0`:'TURN_OFF_HEATERS'].join('\n')).catch(()=>{});
    fault=()=>failed(kind=='load'?'The load did not end':'The unload did not end')(e); if(n) fault();
  }).then(async()=>{ await pause(600); const l=(s.filament_steps||{}).last||{}; if(!n&&kind=='load') setNo(true); own.job=null; later();
    // The printer felt that no plastic came: now a person must push. Without that, no window
    const push=!n&&kind=='load'&&v.guesses&&lastSaid()!==was&&l.head===0&&l.needs=='push'; if(push) return pushIn(true); if(!n&&fault) return fault();
    if(!n&&kind=='load'&&ended&&!l.stopped&&!l.problem&&(s['filament_switch_sensor nozzle_filament_0']||{}).filament_detected&&(s['gcode_button nozzle_pla']||{}).state=='PRESSED') loadedT0(); later() });
}
// Toolhead 0 has no feeder. This window follows its two sensors, and Load works when the filament is in the head
function pushIn(again){
  open(`${top('Load toolhead 0')}${again?'<p class="hot" style="margin-bottom:10px">No plastic came out. Push the filament in again.</p>':''}<p class="name" style="white-space:normal" id="pI"></p><p class="muted" id="pW"></p><div class="two"><button class="b" data-d="close">Go back</button><button class="b main" data-d="go" id="pL">Load</button></div>`,
    {go(){ if(!v.free||!v.heads[0].inside) return; close(); filamentJob('load',0) }});
  live=()=>{ if(!v.free) return close(); const h=v.heads[0], at=h.inside?2:h.state==0?0:1;
    text('#pI',['Put the filament into the sensor','Pinch the two levers and push the filament in','Push the filament in until the gear holds it'][at]); text('#pW',['The sensor is on the left side of the printer.','The levers are on the left and right of the cable.','Then release the levers and click Load.'][at]); lock($('#pL'),at<2?'Push the filament into the toolhead first.':'') }; live();
}
// Nothing in the printer can tell if the gear of toolhead 0 holds the filament, so a person says it
// A completed load with filament at both sensors: toolhead 0 is loaded. The old filament came out before, or Load was off
function loadedT0(){
  if(v.guesses&&(s.filament_steps.at_nozzle||[])[0]===false) return setNo(false);      // the printer knows better
  setNo(false); noted++; t0Kept=true; rpc('server.database.post_item',{namespace:'m1d_screen',key:'t0_loaded',value:true}).catch(()=>{}).then(()=>{ noted++; later() });
  if(((s.filament_steps||{}).commands||[]).includes('FILAMENT_AT_NOZZLE')&&(s.filament_steps.at_nozzle||[])[0]!==true) say('Toolhead 0 is not noted as loaded',gcode('FILAMENT_AT_NOZZLE HEAD=0 VALUE=1'));
}
function move(i,d){
  if(!v.free||!v.homed) return; const pos=(s.gcode_move||{}).gcode_position||[0,0,0], max=(s.toolhead||{}).axis_maximum||[304,295,340], by=d*size;
  own.goal=own.goal||[]; const now=own.goal[i]!=null?own.goal[i]:pos[i], most=i==2?max[2]:Math.min(i?295:1000,max[i]);
  // Up to the edge and no further. At the back it stops before the docks. A big step stops 1 mm above the bed
  const to=by<0?Math.min(now,Math.max(i==2&&size>1?1:0,now+by)):Math.max(now,Math.min(most,now+by)), step=Math.round((to-now)*1000)/1000;
  if(Math.abs(step)<.001) return;
  own.goal[i]=to; own.moved=Date.now(); clearTimeout(own.settle); own.settle=setTimeout(()=>{own.goal=null;later()},2500);
  say('The printer did not move',gcode(`SAVE_GCODE_STATE NAME=_m1d_page\nG91\nG1 ${'XYZ'[i]}${step} F${i==2?900:6000}\nRESTORE_GCODE_STATE NAME=_m1d_page`)); draw();
}

// ---------- windows ----------
const dlg=$('#dlg'); let redo=null, live=null;
function open(h,acts={},re=null){ dlg.innerHTML=h; dlg.acts=acts; redo=re; live=null; if(!dlg.open) dlg.showModal(); dlg.focus() }
const close=()=>{ redo=null; live=null; if(dlg.open) dlg.close() };
const top=(t,x='')=>`<div class="dh">${x}<h2>${t}</h2><button class="b sq" data-d="close" aria-label="Close">${ic('x')}</button></div>`;
function sure(t,why,yes,f,can=()=>true,kind='stop'){ open(`${top(t)}<p class="muted">${why}</p><div class="two"><button class="b" data-d="close">Go back</button><button class="b ${kind}" data-d="yes">${yes}</button></div>`,{yes(){ if(!can()) return close(); close(); f() }}); live=()=>{ if(!can()) close() } }
function temp(title,get,put,max,pre){
  let x=clamp(Math.round(get()[1]||pre[1]),0,max);
  open(`${top(title)}<p class="muted" style="text-align:center" id="tN"></p><div class="big"><button class="b sq" data-d="less" aria-label="5 less">${ic('minus')}</button><strong id="tV"></strong><button class="b sq" data-d="more" aria-label="5 more">${ic('plus')}</button></div><div class="pre">${pre.map(y=>`<button class="b" data-d="p${y}">${y}°</button>`).join('')}</div><div class="two"><button class="b" data-d="off" id="tO">Turn off</button><button class="b main" data-d="go" id="tG"></button></div>`,
    Object.assign({less(){x=Math.max(30,x-5)},more(){x=Math.min(max,x+5)},off(){put(0);close()},go(){put(x);close()}},Object.fromEntries(pre.map(y=>['p'+y,()=>{x=y}]))));
  live=()=>{ const [now,to]=get(); text('#tN','Now '+heat(now,to)); text('#tV',x+'°'); text('#tG',`${x==Math.round(to)?'Keep at':x>now?'Heat to':'Cool to'} ${x}°`); lock($('#tO'),to?'':'The heater is off already.'); const no=!v.ready||v.work&&!v.live||v.stirs?v.lock:''; lock($('#tG'),no); if(no&&to) lock($('#tO'),no) }; live();
}
const headTemp=n=>{ const h=v.heads[n], y=TEMPS[h.kind]||[200,220], pre=[...new Set([y[0],h.max||y[1],240,200])].slice(0,3).sort((a,b)=>a-b); temp('Toolhead '+n,()=>[v.heads[n].now,v.heads[n].to],t=>setHead(n,t),280,pre) };
function head(n){
  const facts=()=>{ const h=v.heads[n], full=h.state!=0&&(h.state!=4||h.inside);
    const T='toolhead '+n, wayIn=h.takes?`The AFS takes in the filament for ${T}. Wait until it is ready.`:'';
    const why=v.lock?v.lock:wayIn?wayIn:h.tube&&h.tube.state=='stuck'?'The filament does not move. Check the spool.':h.endIn?'Unloaded. The end is still in the toolhead.':!h.told||h.type=='N/A'||!h.max?'Set the filament type first, with Edit filament.':h.state==3?`The AFS is empty for ${T}. Unload the old filament first.`:h.loose?'Unloaded. Pull the filament out.':h.piece?'Check toolhead 0 for a piece of filament.':h.state==0?(n?'Put filament into the AFS first.':'Put the filament into the sensor.'):h.unsure?'The filament may not be loaded.':h.push?(h.inside?'The filament is not loaded yet.':'Push the filament into the head.'):'';
    const able=v.free&&h.told&&h.type!='N/A'&&h.max>0, load=able&&!h.loose&&h.state!=2&&h.state!=3&&(h.state!=0||!n)&&!h.takes, unload=able&&!h.loose&&!h.endIn&&!h.takes&&(h.state==2||h.inside||h.unsure||n>0&&h.state==1);
    const need=h.needs!=null&&v.live?h.needs:null;
    $('#hS').innerHTML=spool(h.c,full);
    $('#hF').innerHTML=`<dt>Filament</dt><dd>${h.told?esc(`${h.maker} ${h.type}`):'Not set'}</dd>${h.left!=null?`<dt>Left on the spool</dt><dd>${Math.round(h.left)} g</dd>`:''}${h.state==4?'':`<dt>State</dt><dd>${h.push&&!h.inside?'Push it in':h.loose||h.endIn?'Unloaded':h.tube?({waiting:'Waiting for the AFS',back:'Winding the filament back',moving:'Feeding into the AFS'+(h.tube.total>0?' '+clamp(Math.round(100*h.tube.distance/h.tube.total),0,100)+'%':''),stuck:'Does not move'}[h.tube.state]||'Ready to load'):['Empty','Not loaded','Loaded','AFS empty'][h.state]}</dd>`}<dt>Temperature</dt><dd class="${warm(h.now,h.to)}">${heat(h.now,h.to)}</dd>${h.fan==null?'':`<dt>Nozzle fan</dt><dd>${h.fan>0?Math.round(h.fan*100)+'%':'Off'}</dd>`}${need!=null?`<dt>Needs in this print</dt><dd ${h.left!=null&&h.left<need?'class="bad"':''}>${Math.round(need*10)/10} g</dd>`:''}`;
    const said=why||(h.state==2?'':'You cannot do this now.');
    lock($('#hL'),load?'':h.state==2&&!v.lock?`Toolhead ${n} is loaded already.`:said); lock($('#hU'),unload?'':h.state==0&&!v.lock?`Toolhead ${n} has no filament to unload.`:said||'You cannot do this now.'); lock($('#hT'),!v.ready||v.work&&!v.live||v.stirs?v.lock:''); lock($('#hE'),!v.known?v.lock:(CAN_SAVE&&!v.runs?!filWs:!s.print_ahead)?'The filament program of the printer does not answer.':''); text('#hW',filWs?why:'The filament program of the printer does not answer.');
  };
  open(`${top('Toolhead '+n,'<svg viewBox="0 0 64 60" width="64" id="hS"></svg>')}<dl class="facts" style="margin:0" id="hF"></dl>
  <div class="two"><button class="b main" data-d="load" id="hL">Load</button><button class="b main" data-d="unload" id="hU">Unload</button><button class="b" data-d="edit" id="hE">Edit filament</button><button class="b" data-d="temp" id="hT">Temperature</button></div><p class="why muted" id="hW"></p>`,
  {load(){ if(n){ close(); filamentJob('load',n) }else if(v.guesses&&noz0()){ close(); filamentJob('load',0) }else pushIn() },unload(){ close(); filamentJob('unload',n)},temp(){headTemp(n)},edit(){edit(n)}});
  live=facts; facts();
}
// Nothing is kept before Save. Each way out asks when something is changed
const SOVOLS=['Sovol','Generic'], MAKERS=['Bambu Lab','SUNLU','ELEGOO','eSUN','Polymaker','Overture','Creality','Anycubic','JAYO','Hatchbox','Prusament','Eryone','Inland','Geeetech','ZIRO','Amolen','Kingroon','DEEPLEE','TINMORRY','QIDI Tech','FLASHFORGE','Duramic 3D','Spectrum','Devil Design','3DJAKE','colorFabb','Fillamentum','Fiberlogy','Protopasta','3DXTech'];
// The same list and order as the touchscreen: roughly by use. The owner's first ones (makes_first in the printer's database) stand at the top
let firstMakes=[];
const makeList=()=>{ const seen={}; return [...firstMakes,...SOVOLS,...MAKERS,...ownMakers()].filter(m=>{ const k=m.toLowerCase(); return !seen[k]&&(seen[k]=true) }) };
const makeNamed=t=>{ const n=cleanMaker(t), l=n.toLowerCase(); return [...SOVOLS,...MAKERS,...firstMakes,...ownMakers()].find(m=>m.toLowerCase()==l)||n };
const TEMPS={'PLA':[190,220],'PLA-Silk':[210,240],'PLA-CF':[210,230],'PETG':[210,250],'ABS':[250,280],'ASA':[240,260],'TPU':[230,250],'TPU-80A':[230,250],'TPU-85A':[230,250],'TPU-90A':[230,250],'TPU-95A':[230,250],'PC':[250,300],'PA':[240,270],'PA-CF':[240,270],'PVA':[190,220]};
const SW=['000000','6a6a6a','ffffff','ff0000','ff7b00','eeff00','00ff80','0084ff','0800ff','9956e5','d8b2d2','bc948a','b08a5e','744242'];
// The types of the touchscreen, roughly by use: the name, then the nearest types of Sovol's program, the best one first. That program is told only
// a type that it knows. The printer keeps the name beside the toolhead, with the type and colour it belongs to
const KINDS=[['PLA'],['PLA+','PLA'],['PLA Matte','PLA'],['PLA-Silk','PLA'],['PLA High Speed','PLA'],['PETG'],['PETG High Speed','PETG'],['TPU','TPU 95A'],['TPU 95A','TPU'],['TPU 90A','TPU','TPU 95A'],['TPU 85A','TPU'],['TPU High Speed','TPU 95A','TPU'],['ABS'],['ASA','ABS'],['PLA-CF','PLA'],['PETG-CF','PETG'],['PLA Wood','PLA'],['PLA Marble','PLA'],['PLA Metal','PLA'],['PLA Glow','PLA'],['PLA Sparkle','PLA'],['PCTG','PETG'],['PC'],['PA'],['PA-CF','PA'],['PA-GF','PA'],['PET-CF','PA-CF','PA'],['ABS-GF','ABS'],['ASA-CF','ASA'],['HIPS','ASA'],['PVA','PLA'],['BVOH','PVA','PLA'],['PLA Support','PLA'],['PP','PETG']];
let ownTypes=[];        // added by the owner on the touchscreen: {name, like, heat}, heat is the temperature for a load
const flat=t=>String(t||'').toLowerCase().replace(/[^a-z0-9+]/g,''), ownType=t=>ownTypes.find(o=>flat(o.name)===flat(t));
const told=t=>{ const o=ownType(t), n=o?o.like:t, k=KINDS.find(k=>flat(k[0])===flat(n)); for(const x of [n,...(k?k.slice(1):[])]){ const f=Object.keys(TEMPS).find(y=>flat(y)===flat(x)); if(f) return f } return '' };
const typeList=()=>{ const seen={}; return [...KINDS.map(k=>{ const b=told(k[0]); return flat(b)===flat(k[0])?b:k[0] }),...Object.keys(TEMPS),...ownTypes.filter(o=>told(o.name)).map(o=>o.name)].filter(t=>{ const f=flat(t); return !seen[f]&&(seen[f]=true) }) };
const readTypes=l=>(Array.isArray(l)?l:[]).filter(o=>o&&o.name&&o.like).map(o=>({name:cleanMaker(o.name),like:String(o.like),heat:clamp(Math.round(+o.heat)||(TEMPS[told(o.like)]||[0,220])[1],180,300)})).filter(o=>o.name);
const cleanMaker=t=>String(t).replace(/[^A-Za-z0-9 .+-]/g,' ').replace(/\s+/g,' ').trim().slice(0,20);
function edit(n){
  const h=v.heads[n], is={maker:h.maker,type:h.type,c:plain(h.c),left:h.weight==null?'':String(Math.round(h.weight))}, d={...is}, locked=()=>!CAN_SAVE||v.runs; let busy=false;
  const changed=()=>['maker','type','c','left'].some(k=>d[k]!==is[k]);
  const back=()=>{ if(busy) return; if(changed()) ask(); else head(n) };
  const save=async()=>{
    if(busy||!changed()) return; d.maker=makeNamed(d.maker); if(!d.maker||!d.type) return; busy=true; mark();
    const filamentToo=['maker','type','c'].some(k=>d[k]!==is[k]), own1=SOVOLS.includes(d.maker)?'':d.maker, x=[],
      kind=d.type===is.type&&h.kind||told(d.type)||h.kind||d.type, keepMake=own1?`${own1}/${kind}/${d.c}`:'', keepType=d.type===kind?'':`${d.type}/${kind}/${d.c}`, saved=k=>String(vars()[k+n]||''); let title='The filament is not saved';
    try{
      if(filamentToo&&locked()) throw Error('Pause the print to change make, type or colour.');
      if(filamentToo){
        const was=fil[n]||{}, temps=kind===h.kind&&+was.temperature_max?[+was.temperature_min||TEMPS[kind]?.[0]||190,+was.temperature_max]:TEMPS[kind]||[190,220];
        await filSave(n,{type:kind,c:d.c,supplier:own1?'Generic':d.maker,temps}); title='Only a part is saved';
        x.push(`SAVE_VARIABLE VARIABLE=head_maker_t${n} VALUE='"${keepMake}"'`); if(saved('head_type_t')!==keepType) x.push(`SAVE_VARIABLE VARIABLE=head_type_t${n} VALUE='"${keepType}"'`);
        if(own1&&!MAKERS.includes(own1)&&!ownMakers().includes(own1)) x.push(`SAVE_VARIABLE VARIABLE=head_makers_own VALUE='"${[...ownMakers(),own1].slice(-40).join('/')}"'`);
      }
      if(d.left!==is.left&&s.print_ahead) x.push(`SPOOL_LEFT HEAD=${n} GRAMS=${d.left===''?'OFF':+d.left}`);
      if(x.length){ await gcode(x.join('\n'));
        // Klipper sends its new values a moment later
        const kept=()=>{ const l=v.heads[n].weight; return (!filamentToo||saved('head_maker_t')===keepMake&&saved('head_type_t')===keepType)&&(d.left===is.left||(d.left===''?l==null:l!=null&&Math.abs(l-d.left)<1)) };
        for(let i=0;i<12&&!kept();i++){ await pause(250); draw() }
        if(!kept()) throw Error(filamentToo?'The printer did not keep the make, the type or the grams.':'The printer did not keep the grams.') }
      busy=false; draw(); head(n);
    }catch(e){ busy=false; if(!online) mark(); failed(title)(e) }
  };
  const ask=()=>open(`${top('Save the changes?')}<p class="muted">You changed the filament of toolhead ${n}.</p><div class="two"><button class="b" data-d="no">Discard</button><button class="b main" data-d="yes">Save</button></div>`,{yes(){show();save()},no(){head(n)}},()=>show());
  const opts=(l,x)=>(l.includes(x)||!x?l:[x,...l]).map(y=>`<option ${y===x?'selected':''}>${esc(y)}</option>`).join('');
  const mark=()=>{ if(!$('#edSave')) return; const c=changed(); $('#edSave').className='b '+(c?'main':'wait'); $('#edSave').disabled=busy; text('#edSave',busy?'Saving':'Save'); $('#edS').innerHTML=spool('#'+d.c,true); $('#edC').value='#'+d.c; dlg.querySelectorAll('[data-c]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.c==d.c)) };
  const show=()=>{ open(`<div class="dh"><svg viewBox="0 0 64 60" width="64" id="edS"></svg><h2>Edit toolhead ${n}</h2><button class="b sq" data-d="back" aria-label="Back">${ic('x')}</button></div>
  <div class="ed"><label for="edM">Make</label><select id="edM">${opts(makeList(),d.maker)}<option value="+">Other name</option></select><input id="edN" maxlength="20" aria-label="Name of the make" placeholder="Name of the make" hidden style="grid-column:2"><label for="edT">Type</label><select id="edT">${opts(typeList(),d.type=='N/A'?'':d.type)}</select><span>Colour</span><div class="sws">${SW.map(c=>`<button data-c="${c}" style="background:#${c}" aria-label="Colour ${c}"></button>`).join('')}</div><label for="edC">Own colour</label><input type="color" id="edC">${s.print_ahead?`<label for="edG">Left, in grams</label><input type="number" id="edG" min="0" max="5000" placeholder="Optional" value="${d.left}">`:''}</div>
  ${locked()?`<p class="why muted">${CAN_SAVE?'Pause the print to change make, type or colour.':'Change make, type and colour on the touchscreen for now.'}</p>`:''}<div class="two"><button class="b" data-d="back">Back</button><button class="b" id="edSave" data-d="save">Save</button></div>`,{back,save},back);
  if(!d.type||d.type=='N/A') $('#edT').selectedIndex=-1;
  $('#edM').onchange=e=>{const o=e.target.value=='+';$('#edN').hidden=!o;d.maker=o?$('#edN').value:e.target.value;if(o)$('#edN').focus();mark()}; $('#edN').oninput=e=>{d.maker=e.target.value;mark()}; $('#edT').onchange=e=>{d.type=e.target.value;mark()}; $('#edC').oninput=e=>{d.c=plain(e.target.value);mark()};
  if($('#edG')) $('#edG').oninput=e=>{d.left=e.target.value===''?'':String(clamp(Math.round(+e.target.value||0),0,5000));mark()}; dlg.querySelector('.sws').onclick=e=>{if(e.target.dataset.c){d.c=e.target.dataset.c;mark()}}; if(locked()){ ['#edM','#edT','#edC'].forEach(q=>$(q).disabled=true); dlg.querySelectorAll('[data-c]').forEach(b=>b.disabled=true) } mark() };
  show();
}
// ---------- pages ----------
// The address holds the page (#files), so a link can open it and a new version comes back to it
const VIEWS=['status',...['files','messages','versions'].filter(x=>!Array.isArray(window.M1D_TABS)||window.M1D_TABS.includes(x))], tabbed=x=>VIEWS.includes(x);
let view=VIEWS.includes(location.hash.slice(1))?location.hash.slice(1):'status', list=null, listWhy='', metas={}, kind='prints', inRows=false, listAt=0;
function go(to){ if(!VIEWS.includes(to)) to='status'; const same=to==view; view=to; if(location.hash.slice(1)!=(to=='status'?'':to)) history.replaceState(null,'',to=='status'?location.pathname:'#'+to); if(!frame.hidden) mainsail(false); if(to=='status'){ $('#page').innerHTML='' } else if(!same||!$('#page').firstChild) PAGES[to](); show(); draw() }
function show(){ const st=view=='status'; $('main').hidden=!st||!frame.hidden; $('#page').hidden=st||!frame.hidden; $$('#nav button').forEach(b=>frame.hidden&&b.dataset.v==view?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current')); camera() }
addEventListener('hashchange',()=>go(location.hash.slice(1)||'status'));
const files=()=>tabbed('files')?go('files'):filesWindow();
// Calibrations and tests have their own list, with the touchscreen's rule: the file name decides
const kindOfFile=f=>{ const n=stem(f).replace(/^Sovol M1D_/i,''); return /^m1d-(flow|k)-test/.test(n)?'own':/^(first[-_ ]layer|flow[-_ ]?rate|flow[-_ ](test|calibration)|yolo(?![a-z])|pa[-_ ](test|line|pattern|tower)|pressure[-_ ]advance|k[-_ ](factor|line|test)(?![a-z])|temp(erature)?[-_ ]tower|retraction[-_ ](test|tower)|max[-_ ]?(flow|volumetric)|vfa(?=_|[- ](test|tower|speed)|$)|input[-_ ]shaping|tolerance[-_ ]test|blend-lift|purge-ways|m1d-7-head)/i.test(n)?'other':'prints' };
async function readFiles(){ const me=++listAt; try{ const l=(await rpc('server.files.list',{root:'gcodes'})).filter(f=>!/(^|\/)\./.test(f.path)&&!f.path.includes('m1d-changed/')).sort((a,b)=>b.modified-a.modified); if(me!=listAt) return; list=l; listWhy='' }catch(e){ if(me!=listAt) return; listWhy=reason(e) } if(view=='files') filesDraw() }
function filesPage(){
  $('#page').innerHTML=`<div class="ph"><div class="tabs" id="fK" role="tablist"><button role="tab" data-k="prints">Prints</button><button role="tab" data-k="other">Other</button></div><p class="muted" id="fW"></p><button class="b sq" data-r="0" aria-label="Pictures" title="Pictures">${ic('grid')}</button><button class="b sq" data-r="1" aria-label="List" title="List">${ic('rows')}</button></div><div id="fL"></div>`;
  filesDraw(); readFiles(); rpc('server.database.get_item',{namespace:'m1d_screen',key:'files_in_rows'}).then(r=>{ if(!!r.value!=inRows){ inRows=!!r.value; if(view=='files') filesDraw() } }).catch(()=>{});
}
const low=(f,m)=>`<span class="time">${mins2(m&&m.estimated_time||nameTime(f.path))}</span><span>${m&&m.filament_weight_total?Math.round(m.filament_weight_total)+' g':''}</span><span class="muted">${when(f.modified)}</span>`, mins2=x=>x?mins(x):'';
let watch=null, busyMeta=0, queue=[];
function filesDraw(){
  const box=$('#fL'); if(!box) return; const l=(list||[]).filter(f=>kindOfFile(f.path)==kind);
  $$('#fK button').forEach(b=>b.setAttribute('aria-selected',b.dataset.k==kind)); $$('.ph [data-r]').forEach(b=>b.setAttribute('aria-pressed',(b.dataset.r=='1')==inRows));
  box.className=inRows?'rows':'grid'; if(!l.length) box.className='';
  box.innerHTML=l.length?l.map(f=>`<button class="card" data-f="${esc(f.path)}" title="${esc(stem(f.path))}"><div class="pi">${ic('layers')}</div><div class="name">${esc(nameOf(f.path))}</div><div class="low">${low(f)}</div></button>`).join(''):`<p class="muted">${esc(listWhy||(list?kind=='prints'?'No prints on the printer.':'No other files on the printer.':'Reading the files'))}</p>`;
  // Pictures and grams come only for the cards that a person sees
  if(watch) watch.disconnect(); queue=[]; watch=new IntersectionObserver(es=>{ es.forEach(e=>{ if(e.isIntersecting){ watch.unobserve(e.target); queue.push(e.target) } }); feed() },{root:$('#page'),rootMargin:'300px'}); box.querySelectorAll('.card').forEach(e=>watch.observe(e)); marks();
}
function feed(){ while(busyMeta<4&&queue.length){ const e=queue.shift(), p=e.dataset.f, f=(list||[]).find(x=>x.path===p); if(!f||!e.isConnected) continue; const put=m=>{ if(!e.isConnected) return; const u=picture(p,m); if(u){ const i=new Image; i.alt=''; i.onload=()=>e.querySelector('.pi').replaceChildren(i); i.src=u } e.querySelector('.low').innerHTML=low(f,m) };
  if(metas[p]&&metas[p].at===f.modified){ put(metas[p].m); continue } busyMeta++; rpc('server.files.metadata',{filename:p}).then(m=>{ metas[p]={at:f.modified,m}; put(m) },()=>{}).then(()=>{ busyMeta--; feed() }) } }
function marks(){ const now=v&&v.live?v.ps.filename:''; $$('#fL .card').forEach(e=>e.classList.toggle('now',!!now&&e.dataset.f===now)); if($('#fW')) text('#fW',!v?'':v.live?'The marked file prints now':v.lock) }
async function askPrint(file,back){
  const m=await rpc('server.files.metadata',{filename:file}).catch(()=>({})), u=picture(file,m), types=[...new Set(String(m.filament_type||'').split(';').filter(Boolean))].join(', ');
  open(`${top('Print this file?')}<div style="display:flex;gap:16px;align-items:center">${u?`<img src="${esc(u)}" alt="" width="120">`:''}<div><p class="name" style="white-space:normal;overflow-wrap:anywhere">${esc(nameOf(file))}</p>${m.estimated_time?`<p class="time">${mins(m.estimated_time)}</p>`:''}<p class="muted">${esc([m.filament_weight_total?Math.round(m.filament_weight_total)+' g':'',types].filter(Boolean).join(', '))}</p></div></div><p class="muted" style="margin-top:12px">Is the plate empty?</p><div class="two"><button class="b" data-d="back">Back</button><button class="b main" data-d="go" id="pG">${ic('play')}Print</button></div>`,
    {back(){back?back():close()},go(){ if(!v.free||v.live) return; close(); go('status'); say('The print did not start',rpc('printer.print.start',{filename:file},0)) }});
  live=()=>lock($('#pG'),v.live?'A print runs already.':v.lock); live();
}
function msgsPage(){ delete last['#mL']; $('#page').innerHTML='<div class="wrap p" id="mL"></div>'; msgsDraw(true) }
function msgsDraw(fresh){
  const box=$('#mL'); if(!box||view!='messages') return; const l=errors.slice().reverse(), halt=v&&v.p=='halt'?String((s.webhooks||{}).state_message||'').trim():'', now=Date.now()/1000;
  if(fresh) box.dataset.to=seenTo; const to=+box.dataset.to;
  html('#mL',(halt?`<p class="bad" style="font-weight:600">The printer has stopped</p><p class="muted" style="white-space:pre-line;overflow-wrap:anywhere;margin-bottom:12px">${esc(halt)}</p>`:'')+(l.length?l.map(m=>`<div class="msg"><p class="${m.time>to?'bad':''}" style="overflow-wrap:anywhere">${esc(short(m.text))}</p><p class="muted">${new Date(m.time*1000).toLocaleString(undefined,{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})}</p></div>`).join(''):halt?'':'<p class="muted">No messages.</p>'));
  // Read here is read on the touchscreen too
  if(v&&v.news&&!document.hidden){ seenTo=now; v.news=0; rpc('server.database.post_item',{namespace:'m1d_screen',key:'messages_seen',value:now}).catch(()=>{}) }
}
const msgs=()=>tabbed('messages')?go('messages'):msgsWindow();
// Without their tabs: the windows of version 10
let filesOpen=null;
async function filesWindow(){
  open(`${top('Files')}<p class="muted" id="fW">Reading the files</p><div id="fL"></div>`); let l;
  try{ l=(await rpc('server.files.list',{root:'gcodes'})).filter(f=>!/(^|\/)\./.test(f.path)).sort((a,b)=>b.modified-a.modified) }catch(e){ if($('#fW')) text('#fW',reason(e)); return }
  if(!$('#fL')) return; filesOpen=()=>{ if($('#fL')) filesWindow() };
  $('#fL').innerHTML=l.slice(0,60).map((f,i)=>`<button class="t f" data-d="f${i}" title="${esc(stem(f.path))}">${ic('layers')}<span>${esc(nameOf(f.path))}</span><b class="time">${nameTime(f.path)?mins(nameTime(f.path)):''}</b><b class="muted">${when(f.modified)}</b></button>`).join('');
  live=()=>{ if(!$('#fL')) return; const no=v.live?'You cannot start a file during a print.':v.job||own.job?'Wait for the filament. Then you can start a file.':!v.free?'Wait for the printer. Then you can start a file.':''; text('#fW',l.length?no:'No files on the printer.'); $('#fW').hidden=!$('#fW').textContent; $('#fL').querySelectorAll('button').forEach(b=>b.disabled=!!no) }; live();
  l.slice(0,60).forEach((f,i)=>dlg.acts['f'+i]=()=>askPrint(f.path,filesWindow));
}
function msgsWindow(){
  const l=errors.slice().reverse(), halt=v.p=='halt'?String((s.webhooks||{}).state_message||'').trim():'', now=Date.now()/1000;
  open(top('Messages')+(halt?`<p class="bad" style="font-weight:600">The printer has stopped</p><p class="muted" style="white-space:pre-line;overflow-wrap:anywhere">${esc(halt)}</p>`:'')+(l.length?l.map(m=>`<div class="msg"><p class="${m.time>seenTo?'bad':''}" style="overflow-wrap:anywhere">${esc(short(m.text))}</p><p class="muted">${new Date(m.time*1000).toLocaleString(undefined,{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})}</p></div>`).join(''):halt?'':'<p class="muted">No messages.</p>')+`<p class="muted" style="margin-top:14px;font-size:14px">Device page ${esc(BUILD)}</p>`);
  // Read here is read on the touchscreen too
  if(v.news){ seenTo=now; rpc('server.database.post_item',{namespace:'m1d_screen',key:'messages_seen',value:now}).catch(()=>{}); draw() }
}
// Versions: only what the printer itself says. Nothing here starts an update
let vers=null;
async function versPage(){
  $('#page').innerHTML='<div class="wrap p" id="vL"><p class="muted">Reading the versions</p></div>';
  const no=()=>null, [k,m,mod,o]=await Promise.all([rpc('printer.info').catch(no),rpc('server.info').catch(no),fetch('/server/m1d_update/status').then(r=>r.ok?r.json():null).then(r=>r&&r.result).catch(no),rpc('printer.objects.list').catch(no)]);
  const names=((o||{}).objects||[]).filter(x=>x=='mcu'||x.startsWith('mcu ')), st=names.length?await rpc('printer.objects.query',{objects:Object.fromEntries(names.map(x=>[x,['mcu_version']]))}).catch(no):null;
  vers={k,m,mod,boards:names.map(x=>[x=='mcu'?'Main board':x.slice(4).replace(/_/g,' '),((st||{}).status||{})[x]?.mcu_version||'']).filter(x=>x[1])}; if($('#vL')&&view=='versions') versDraw();
}
const cleanV=x=>String(x||'').replace(/-g[0-9a-f]{6,}/,'').replace(/-dirty$/,'')||'Not known';
function versDraw(){
  const {k,m,mod,boards}=vers, row=(i,t,line,n,more='')=>`<div class="ver">${ic(i)}<div><b>${t}</b>${line?`<p class="muted">${line}</p>`:''}${more}</div><div class="vn">${n}</div></div>`;
  let l='';
  if(mod) l+=row('layers','M1D Unleashed',mod.byHand?'Installed by hand. Updates are not in use yet.':mod.fresh?`Version ${esc(mod.newest)} is ready. Start it on the touchscreen: Settings, System.`:mod.problem?esc(mod.problem):mod.none?'No version is published yet.':'This is the newest version.',mod.byHand?'':esc(mod.installed),mod.fresh&&(mod.changes||[]).length?`<ul style="margin:6px 0 0;padding-left:20px">${mod.changes.slice(0,6).map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'');
  l+=row('external-link','Device page','This page updates itself.',esc(BUILD)); if(k) l+=row('gauge','Klipper','Moves and heats the printer',esc(cleanV(k.software_version))); if(m) l+=row('hard-drive','Moonraker','Connects this page to the printer',esc(cleanV(m.moonraker_version)));
  if(boards.length) l+=row('cpu','Boards',boards.map(b=>`<span class="vb">${esc(b[0])}</span>`).join(''),boards.map(b=>`<span class="vb">${esc(cleanV(b[1]))}</span>`).join('')).replace('class="vn"','class="vn" style="align-self:end"');
  $('#vL').innerHTML=l;
}
const PAGES={files:filesPage,messages:msgsPage,versions:versPage};
dlg.addEventListener('cancel',e=>{ e.preventDefault(); redo?redo():close() });
dlg.addEventListener('click',e=>{ if(e.target==dlg) return redo?redo():close(); const b=e.target.closest('[data-d]'); if(!b) return; if(b.dataset.d=='close') return redo?redo():close(); const f=dlg.acts[b.dataset.d]; if(f) f(); draw() });

// ---------- buttons ----------
const wish=(k,method,what)=>{ own[k]=Date.now(); draw(); rpc(method,{},0).then(later,e=>{own[k]=0;failed(what)(e)}) };
const ACTS={pause(){wish('pausing','printer.print.pause','The print did not pause')},resume(){wish('resuming','printer.print.resume','The print did not continue')},
  stop(){sure('Stop this print?',(v.starting?'The printer finishes its start steps first. ':'')+'It cannot continue later. You can start it again from Files.','Stop print',()=>wish('stopping','printer.print.cancel','The print did not stop'),()=>v.live)},
  cancel(){ post('/printer/filament_steps/stop').then(later,failed('The job did not stop')) },files,again(){ const f=againOf(); if(f) askPrint(f) },why:msgs};
$('#acts').onclick=e=>{const b=e.target.closest('[data-a]');if(b&&!b.disabled){ACTS[b.dataset.a]();draw()}};
$('#more').onclick=e=>{const b=e.target.closest('[data-f]');if(b&&!b.disabled)askPrint(b.dataset.f)};
$$('#nav button').forEach(b=>b.hidden=!tabbed(b.dataset.v)); $('#nav').hidden=VIEWS.length<2; $('#nav').nextElementSibling.hidden=VIEWS.length>1; $('#files2').hidden=tabbed('files'); $('#bell2').hidden=tabbed('messages'); $('#files2').onclick=files; $('#bell2').onclick=msgs;
$('#nav').onclick=e=>{const b=e.target.closest('[data-v]');if(b) go(b.dataset.v)};
$('#page').onclick=e=>{ const k=e.target.closest('[data-k]'), r=e.target.closest('[data-r]'), f=e.target.closest('[data-f]'); if(k){ kind=k.dataset.k; filesDraw() } else if(r){ inRows=r.dataset.r=='1'; rpc('server.database.post_item',{namespace:'m1d_screen',key:'files_in_rows',value:inRows}).catch(()=>{}); filesDraw() } else if(f) askPrint(f.dataset.f) };
$('#heads').onclick=e=>{const b=e.target.closest('.h');if(b){filRead();head(+b.dataset.n)}};
$('#bed').onclick=()=>temp('Bed',()=>v.bed,t=>say('The temperature did not change',gcode('M140 S'+t)),100,[55,60,80]);
$('#noz').onclick=()=>headTemp(Math.max(0,v.sel));
$('#light').onclick=()=>{ const on=!v.light, slow=()=>gcode(`SET_PIN PIN=main_led VALUE=${on?1:0}`); own.light={on,t:Date.now()}; draw(); say('The light did not change',(s.quick_light||{}).available?post('/printer/quick_light/set',{on}).catch(slow):slow()) };
$('#cool').onclick=()=>say('The heat is still on',gcode('TURN_OFF_HEATERS'));
for(const [id,f] of [['speed',x=>'M220 S'+x],['fan',x=>'M106 S'+Math.round(x*2.55)]]){ const e=$('#'+id); e.oninput=()=>{dragging=id;label(id,+e.value)}; e.onchange=()=>{dragging='';own[id]={v:+e.value,t:Date.now()};say(id=='speed'?'The speed did not change':'The fan did not change',gcode(f(+e.value)));setTimeout(later,4100)} }
const fine=d=>say('The height did not change',gcode(s.print_adjust?`NOZZLE_HEIGHT ADJUST=${d}`:`SET_GCODE_OFFSET Z_ADJUST=${d} MOVE=1`)); $('#zd').onclick=()=>fine(-.02); $('#zu').onclick=()=>fine(.02);
$('#tA').onclick=()=>{tab.at='adj';draw()}; $('#tM').onclick=()=>{tab.at='mov';draw()};
$('#sizes').onclick=e=>{if(e.target.dataset.n){size=+e.target.dataset.n;draw()}};
$('#home').onclick=()=>{ own.homing=true; draw(); gcode('G28').catch(failed('The printer did not home')).then(()=>{own.homing=false;later()}) };
$('#pad').onclick=e=>{const b=e.target.closest('[data-m]');if(b&&!b.disabled){const [i,d]=b.dataset.m.split(',').map(Number);move(i,d)}};
// The slicer's window has no real full screen, so the picture fills the whole page
const wide=on=>{ $('#cam').classList.toggle('wide',on); $('#full').setAttribute('aria-label',on?'Back to the page':'Full screen'); $('#full').innerHTML=ic(on?'x':'maximize') };
$('#full').onclick=()=>wide(!$('#cam').classList.contains('wide'));
addEventListener('keydown',e=>{ if(e.key=='Escape'&&!dlg.open) wide(false) });
// The picture is 16:9. SovolSlicer's web view made its box higher than that, with black bars
new ResizeObserver(()=>{ const c=$('#cam'); if(!c.classList.contains('wide')&&c.clientWidth) c.style.setProperty('--high',Math.ceil(c.clientWidth*9/16)+'px') }).observe($('#cam'));
new ResizeObserver(e=>{ const j=$('#job'); j.classList.toggle('tall',j.clientHeight>=230&&j.clientWidth>=680); const roomy=j.clientHeight>=330; j.classList.toggle('roomy',roomy); $('#more').hidden=!roomy }).observe($('#job'));
// Mainsail opens inside this page, because the slicer has no button to go back
const frame=$('#mainsail'); const mainsail=on=>{ if(on&&!frame.src) frame.src='/'; frame.hidden=!on; html('#toMain',on?ic('arrow-left')+'Device page':'Mainsail'); show() }; $('#toMain').onclick=()=>mainsail(frame.hidden);
$('#pict').onload=()=>{ $('#pict').hidden=false; camFail=0; note() }; $('#pict').onerror=()=>{ $('#pict').hidden=true; note(); if($('#pict').getAttribute('src')){ camFail++; setTimeout(camera,Math.min(3000*camFail,30000)) } };
document.addEventListener('visibilitychange',()=>{ camera(); if(!document.hidden) filRead() });
self.modeShown=()=>{for(const k in last)if(/\.(sp|path)$/.test(k))delete last[k];if(v)draw()};
draw(); if(view!='status') PAGES[view](); show(); connect(); filConnect();
setInterval(()=>{ if(!document.hidden) draw() },1000); setInterval(()=>{ if(!document.hidden) filRead() },15000);
}
