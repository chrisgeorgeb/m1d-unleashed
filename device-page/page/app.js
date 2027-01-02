// Device page for the Sovol M1D. All data comes from the printer: Moonraker (/websocket), and Sovol's own
// program (port 8888) for the filament of each head. The page keeps nothing itself.
{
const $=q=>document.querySelector(q), $$=q=>document.querySelectorAll(q), ic=n=>`<svg class="i" aria-hidden="true"><use href="#i-${n}"/></svg>`;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v)), esc=x=>String(x==null?'':x).replace(/[&<>"'`]/g,c=>`&#${c.charCodeAt(0)};`), num=v=>typeof v=='number'&&isFinite(v);
const last={};
const html=(q,h)=>{if(last[q]!==h){last[q]=h;$(q).innerHTML=h}};
const text=(q,t,c)=>{const e=$(q);if(e.textContent!==t)e.textContent=t;if(c!==undefined&&e.className!==c)e.className=c};

// ---------- the printer ----------
const SENSOR=/Sensor '([^']+)' temperature (-?[\d.]+) not in range (-?[\d.]+):(-?[\d.]+)/;
const HEATER=n=>n?'heater_generic Nozzle_'+n:'extruder';
const NOZFAN=n=>n?'heater_fan Nozzle_fan_'+n:'heater_fan extruder_fan';
const WANTED=['webhooks','print_stats','display_status','virtual_sdcard','toolhead','idle_timeout','gcode_move','axis_limit','heater_bed','heater_generic chamber_temp','nozzle_changer','save_variables','print_start','print_ahead','print_adjust','quick_light','output_pin main_led','auxiliary_feed','gcode_macro _HEAD_LOADED','filament_switch_sensor nozzle_filament_0','gcode_button nozzle_pla','filament_steps','heat_in_time','quick_home','phase_correction','test_run','head_torture_test','head_limit_test','file_heads','exclude_object','skip_object','spaghetti_watch','bed_check','head_dock_check','backup_match','maintenance','fan_generic fan0','fan_generic fan1',...[0,1,2,3,4,5,6].map(n=>NOZFAN(n)),...[0,1,2,3,4,5,6].map(HEATER)];
const FIELDS={toolhead:['homed_axes','axis_maximum','extruder'],gcode_move:['position','gcode_position','speed_factor','homing_origin'],auxiliary_feed:['switch_states','nozzle_to_channel','prefeeding','active_prefeed_channel'],idle_timeout:['state'],print_start:['stage','steps','bed_shape','options'],heat_in_time:['on','wanted'],quick_home:['homing'],phase_correction:['job'],test_run:['running','seconds_left','run','tests'],head_torture_test:['running','state','seconds_left','done','count','from','to'],head_limit_test:['running','seconds_left'],virtual_sdcard:['progress','file_size'],save_variables:['variables'],...Object.fromEntries([0,1,2,3,4,5,6].map(n=>[NOZFAN(n),['speed','rpm']]))};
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
function drop(w){ if(ws!==w) return; ws=null; online=false; for(const k in calls){ clearTimeout(calls[k].t); calls[k].no(Error('The connection to the printer was lost.')) } calls={}; own={}; camera(); later(); clearTimeout(again); again=setTimeout(connect,wait); wait=Math.min(wait*2,15000) }
// A phone closes or freezes the connection while its screen is off. When the page shows again, it does not wait
let again=0;
document.addEventListener('visibilitychange',()=>{ if(document.hidden) return; wait=1000; if(!ws){ clearTimeout(again); connect() } else if(online&&Date.now()-heardAt>5000){ askedAt=Date.now()-3500; rpc('server.info',{},0).catch(()=>{}) } });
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
function fileNews(p){ const path=(p.item||{}).path||p.filename||''; if(path&&path===info.file) info={file:'',data:null}; clearTimeout(newsAt); newsAt=setTimeout(()=>{ if(!online) return; readLast(); pastAt=0; if(path) delete metas[path]; if(view=='files') readFiles(); else if(filesOpen&&dlg.open) filesOpen() },800) }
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
    readLast(); readCam(); if(PAGES[view]) PAGES[view]();
    readT0();
    rpc('server.database.get_item',{namespace:'m1d_screen',key:'messages_seen'}).then(r=>+r.value||0).catch(()=>0).then(v=>{ seenTo=Math.max(seenTo,v); return rpc('server.gcode_store',{count:500}) }).then(r=>{ errors=[]; fullText=''; (r.gcode_store||[]).forEach(heard); later() }).catch(()=>{});
  }catch(e){ if(/unauthori[sz]ed/i.test(e.message)) denied=true; if(me==beginning&&online) setTimeout(()=>me==beginning&&online&&begin(),4000) }
  later();
}
// The touchscreen keeps three notes: t0_loaded; unloaded = toolheads whose end still lies at the sensor after an unload;
// head_empty = T1 to T6 for which _HEAD_LOADED still says 1 after an unload. Only the touchscreen writes the last two.
// They change while this page is open, so read them again from time to time.
// The whole list is read, because a missing key is an error in Moonraker's log
function readT0(){ const w=noted; rpc('server.database.get_item',{namespace:'m1d_screen'}).then(r=>{ if(w!=noted) return; const l=r.value||{}, list=x=>Array.isArray(x)?x.map(Number):[]; t0Kept=l.t0_loaded==null?null:l.t0_loaded; seenTo=Math.max(seenTo,+l.messages_seen||0); lastEnd=l.last_end&&typeof l.last_end=='object'?l.last_end:null; outs=list(l.unloaded); if(!outs.includes(0)) setGone(false); emptied=list(l.head_empty); ownTypes=readTypes(l.own_types); ownColours=readColours(l.own_colours); firstMakes=(Array.isArray(l.makes_first)?l.makes_first:[]).map(m=>makeNamed(m)).filter(Boolean); later() }).catch(()=>{}) }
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
// Klipper gives only the first line of an error with "!!". The full text comes just before it, and it can name the sensor.
// The same error again, with no other between them, stays one message with the last time
let fullText='';
function heard(l){
  const m=String(l.message); if(/^\/\//.test(m)){ fullText=m.replace(/^\/\/ ?/gm,'').trim(); return } if(!/^!!/.test(m)) return;
  let text=m.replace(/^!+\s*/,'').trim(); const sensor=SENSOR.exec(fullText); if(sensor&&!SENSOR.test(text)&&fullText.split('\n')[0].trim()===text) text+='\n'+sensor[0]; fullText='';
  const old=errors[errors.length-1]; if(old&&old.text===text) old.time=Math.max(old.time,l.time); else errors.push({time:l.time,text}); errors=errors.slice(-30);
}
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
function note(){ const i=$('#pict'), t=!online?'':!cam?'No camera found':i.hidden?'No picture from the camera. Trying again.':''; text('#camNote',t); $('#camNote').hidden=!t }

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
  if(!filWs||filWs.readyState!=1) throw Error('The filament service is not responding.');
  filSend(1,1,31,{params_type:2,params:{head_num:String(n),filament_type:d.type,filament_color:d.c,filament_supplier:d.supplier,temperature_min:String(d.temps[0]),temperature_max:String(d.temps[1])}});
  // Show the fact: read it back until the printer has it. Only an answer from after the save counts
  let bad=[], seen=false;
  for(let i=0;i<12;i++){ await pause(i?500:250); const old=fil; filRead(); await pause(200); const h=fil&&fil[n]; if(!h||fil===old) continue; seen=true;
    bad=[[h.filament_type===d.type,'type'],[plain(h.filament_color)===d.c,'colour'],[h.filament_supplier===d.supplier,'make'],[+h.temperature_min===+d.temps[0]&&+h.temperature_max===+d.temps[1],'temperatures']].filter(x=>!x[0]).map(x=>x[1]);
    if(!bad.length) return }
  throw Error(seen?`The printer did not save: ${bad.join(', ')}.`:'The printer is not responding. Check the filament on the touchscreen.');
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
// A copy with other toolheads (file_heads makes it) stands for the file itself
const ownFile=f=>String(f||'').replace(/^m1d-changed\//,'');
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
  if(f||aux.prefeeding){ const map=aux.nozzle_to_channel||{}, n=f?f.head:Object.keys(map).find(k=>map[k]===aux.active_prefeed_channel); return {title:'New filament'+(n==null?'':' for toolhead '+n),line:f&&f.total>0?`Feeding ${Math.round(f.distance||0)} of ${Math.round(f.total)} mm`:'The AFS is pulling it in',share:f&&f.total>0?clamp((f.distance||0)/f.total,0,1):-1,left:null,step:'',under:'',steps:[]} }
  if(homing||own.homing) return {title:'Homing',line:AXIS[homing]||'Finding the home position',share:-1,left:null,step:'',under:'',steps:[],soft:!homing};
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
  // Some seconds before a toolhead change, the printer turns this heater down while the toolhead still prints. Until the change, its printing temperature counts.
  // A waiting temperature is never above 165. A higher target is the choice of a person, and shows at once
  const ht=s.heat_in_time||{}, last1=runs&&ht.on===true&&sel>=0?o.heads[sel]:null, goal=last1?+(ht.wanted||[])[sel]:0; lastHeat=last1&&last1.to>0&&last1.to<170&&goal>last1.to?sel:-1; if(lastHeat>=0) last1.to=goal;
  const box=s['heater_generic chamber_temp']; o.box=box&&num(box.temperature)?[box.temperature,box.target||0]:null;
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
// Green: within 1 degree of the target for the bed, and 3 for a toolhead. It leaves green a little later, so that the colour does not
// flicker at the limit. Orange: still too cold. Light blue: too hot, it cools down. Outside green both numbers show
const greens={}; let lastHeat=-1;      // the toolhead that prints its last seconds before a change
const warm=(now,to,id='bed')=>{ if(!to||now==null) return ''; if(id===lastHeat) return 'ok'; const [a,b]=id=='bed'?[1,1.5]:[3,4], g=greens[id], ok=Math.abs(now-to)<=(g===to?b:a); greens[id]=ok?to:0; return ok?'ok':now<to?'hot':'cool' };
const heat=(now,to,id)=>{ if(now==null) return '–'; const w=warm(now,to,id); now=Math.round(now); return w&&w!='ok'?`${now} / ${Math.round(to)}°`:`${now}°` };
const mins=x=>{const m=Math.round(x/60);return x<60?'Under 1 min':m>=60?`${Math.floor(m/60)} h ${m%60} min`:`${m} min`};
const clockOf=x=>{const d=new Date(x*1000);return `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`};
const when=x=>{ const d=new Date(x*1000); return d.toDateString()==new Date().toDateString()?clockOf(x):d.toLocaleDateString('en-GB',{day:'numeric',month:'short'}) };
// The words for times are the ones of the touchscreen
const dayAhead=at=>{ const d=new Date(at*1000), n=Math.round((new Date(d).setHours(0,0,0,0)-new Date().setHours(0,0,0,0))/864e5); return n<1?'':n==1?'tomorrow':n<7?d.toLocaleDateString('en-GB',{weekday:'long'}):d.toLocaleDateString('en-GB',{day:'numeric',month:'short'}) };
const endText=at=>{ const day=dayAhead(at); return (day?'Ends '+day+' ':'Finishes at ')+clockOf(at) }, after=sec=>Date.now()/1000+sec;
const about=n=>{ if(n<3) return 'Almost ready'; const x=Math.max(5,Math.round(n/5)*5); return 'About '+(n>=90?mins(n):x<60?x+' s':'1 min'+(x>60?` ${x-60} s`:''))+' left' };
// Only a job of two minutes or more has a finish time. It stays calm: less than 45 s of difference does not change it
let jobEnd={key:'',at:0}; const jobEndText=(key,left)=>{ if(!(left>=(jobEnd.key===key?3:120))){ if(!(left>=3)) jobEnd={key:'',at:0}; return '' } const at=after(left); if(jobEnd.key!==key||Math.abs(at-jobEnd.at)>45) jobEnd={key,at}; return endText(jobEnd.at) };
const lum=c=>[1,3,5].reduce((a,k,i)=>a+parseInt(c.substr(k,2),16)/255*[.3,.59,.11][i],0);
const lightMode=()=>document.documentElement.dataset.mode=='light', hides=c=>lightMode()?lum(c)>.8:lum(c)<.1;
const spool=(c,full)=>full?`<rect x="15" y="9" width="34" height="42" rx="3" fill="${c}" ${hides(c)?'stroke="var(--frame)" stroke-width="2"':''}/>${[21,28,35,42].map(x=>`<path d="M${x} 9h2v42h-2z" fill="#000" opacity=".2"/>`).join('')}<path d="M15 13h34v6H15z" fill="#fff" opacity=".28"/><rect x="7" y="2" width="9" height="56" rx="4" fill="var(--frame)"/><rect x="48" y="2" width="9" height="56" rx="4" fill="var(--frame)"/>`
 :`<rect x="15" y="23" width="34" height="14" fill="var(--core)"/><rect x="7" y="2" width="9" height="56" rx="4" fill="var(--faded)"/><rect x="48" y="2" width="9" height="56" rx="4" fill="var(--faded)"/>`;
const ATHEAD=['purge','shape','pull','cool','finish','dock'];
function tube(h){
  const n=h.n, on=n==v.sel&&v.ready, y=n?(n==v.carried?12:0):on&&(v.live||!!v.job)?12:0, tint={cool:'var(--cool)',hot:'var(--hot)',ok:'var(--ok)','':'var(--frame)'}[warm(h.now,h.to,h.n)], full=h.state!=0&&(h.state!=4||h.inside);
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
let dueJobs=[], due=0, tab='', size=10, dragging='', stalled='';
const later=()=>{ if(!due) due=setTimeout(()=>{due=0;draw()},120) };
const filesB=`<button class="b main" data-a="files">${ic('hard-drive')}Files</button>`, againB=`<button class="b" data-a="again">${ic('play')}Print again</button>`;
const whyB='<button class="b" data-a="why">Details</button>';
const againOf=()=>{ const f=v.last?v.last.file:lastJob?lastJob.filename:'', j=jobs.find(x=>x.filename===f); return j&&j.exists===false&&ownFile(f)===f?'':ownFile(f) };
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
    text('#name',j.head==null?'Filament':`${{unload:'Unload toolhead',load:'Load toolhead'}[kindOf(j)]||'Toolhead'} ${j.head}`); text('#pc',plain?'':pc+'%'); text('#left',num(j.seconds_left)?about(j.seconds_left):''); text('#fin','');
    text('#what',j.stopping?'Cancelling':short(j.text)||'Working',''); text('#layer',steps.length?`Step ${at+1} of ${steps.length}`:''); text('#next','');
    html('#acts',`<button class="b stop" data-a="cancel" ${grey(j.stopping?'It is already being cancelled.':'')}>${ic('x')}Cancel</button>`);
  }else if(p=='off'||p=='boot'||p=='halt'){
    html('#pic',ic('triangle-alert')); text('#name',denied?'The printer refused the connection':{off:'No connection to the printer',boot:'The printer is starting',halt:'The printer has stopped'}[p]); text('#pc','–'); text('#left',''); text('#fin','');
    text('#what',p=='off'?'Trying to reconnect':p=='halt'?'See Details':'Please wait',tint); text('#layer',''); text('#next','');
    html('#acts',p=='halt'?`<button class="b" data-a="why">Details</button>`:'');
  }else if(v.work){
    const w=v.work; fill=w.share>=0?clamp(100*w.share,0,99):0;
    html('#pic',ic(/bed|scan/i.test(w.title)?'layers':w.title=='Homing'?'locate-fixed':/heat/i.test(w.title)?'heater':/toolhead|nozzle|filament/i.test(w.title)?'nozzle':'gauge')); text('#name',w.title); plain=w.share<0; text('#pc',plain?'':Math.floor(fill)+'%');
    text('#left',w.left==null?'':about(w.left)); text('#fin',w.under||jobEndText(w.title,w.left)); text('#what',w.line,'hot'); long=w.line; text('#layer',w.step); text('#next','');
    html('#acts',filesB+(againOf()?againB:''));
  }else if(!v.live){
    jobEnd={key:'',at:0}; const r=v.last, how=r&&r.how, c={done:'ok',ended:'muted',error:'bad'}[how]; plain=!r||r.pct<0; fill=r?Math.max(0,r.pct):0; bar=how=='error'?'bad':how=='done'?'ok':'line';
    html('#pic',r?thumb(r.file,r.meta):ic('layers')); text('#name',r?nameOf(r.file):'No prints yet'); text('#pc',plain?'':Math.floor(r.pct+1e-6)+'%');
    text('#left',r&&r.time?(how=='done'?'Took ':'Ran for ')+mins(r.time).replace('Under','under'):''); text('#fin',r&&r.end?'Ended '+(new Date(r.end*1000).toDateString()==new Date().toDateString()?'at ':when(r.end)+' at ')+clockOf(r.end):'');
    long=!r?'':how=='done'?'Complete':how=='ended'?'Cancelled':'Error'+(r.why?': '+explain(r.why,STOPS).title:''); text('#what',r?long:'Send a print from Prepare',c||''); text('#layer',r?r.layer:'Or choose a file'); text('#next','');
    html('#acts',(how=='error'&&r.why?whyB:'')+filesB+(againOf()?againB:''));
  }else{
    fill=v.pct; html('#pic',thumb(v.file,v.meta)); text('#name',nameOf(v.file)); text('#pc',Math.floor(v.pct+1e-6)+'%');
    const est=v.live&&v.left>=0&&!v.finishing;
    text('#left',v.live?(v.finishing?'':est?mins(v.left)+' left':v.starting&&(info.data||{}).estimated_time?mins(info.data.estimated_time):'Time not known'):''); text('#fin',v.live?(!v.held&&est&&v.left>=60?endText(after(v.left)):''):'');
    const st=(v.start.steps||[]), sAt=st.findIndex(x=>x.seconds==null);
    const waits=questionNow();
    const say=waits&&!own.stopping?askTitle(waits):own.stopping?(v.starting?'Stops when the start steps are finished':'Stopping'):own.pausing?'Pausing':own.resuming?'Resuming':{start:short(v.start.stage)||short(v.msg)||'Starting',print:v.finishing?'Finishing the print':/^Printing\b/.test(v.msg)||!v.msg?(v.sel>=0?'Printing with toolhead '+v.sel:'Changing toolhead'):short(v.msg),pause:trouble&&!own.resuming?explain(trouble,PAUSES).title:solving(v.msg)?solving(v.msg):v.stirs&&v.work&&v.work.title!='The printer is busy'?v.work.title:v.msg&&!/^Printing\b/.test(v.msg)?short(v.msg):'Paused'}[p];
    const bad=trouble&&v.held&&!own.resuming&&!own.stopping&&!waits; if(bad) bar='bad'; text('#what',say,waits?'hot':bad?'bad':tint); long=say;
    text('#layer',p=='start'?(st.length&&sAt>=0?`Step ${sAt+1} of ${st.length}`:''):v.layer&&v.layers?`Layer ${v.layer} of ${v.layers}`:v.layers?v.layers+' layers':'');
    const a=v.ahead; const seenW=v.runs?String((s.spaghetti_watch||{}).notice||''):'', watchW=!seenW?'':/find the bed/.test(seenW)?'The camera cannot see the bed':/looks like spaghetti/.test(seenW)?'Check the print for loose filament':/no results/.test(seenW)?'Spaghetti Detection is not working':seenW;
    text('#next',watchW||(v.live&&a.pause_at?`Will pause before layer ${a.pause_at}`:p=='print'&&num(a.next_head)&&num(a.next_in)&&a.next_in<3600?`Next: T${a.next_head} in ${a.next_in>90?Math.round(a.next_in/60)+' min':a.next_in+' s'}`:''),watchW?'hot':'muted');
    const off=own.stopping?'The print is already stopping.':own.pausing?'The print is pausing.':own.resuming?'The print is about to continue.':'';
    html('#acts',(waits?`<button class="b main" data-a="answer">Answer</button>`:v.held&&(trouble||v.news)?whyB:'')+(waits?'':v.held?`<button class="b main" data-a="resume" ${grey(off)}>${ic('play')}Resume</button>`:p=='print'?`<button class="b main" data-a="pause" ${grey(off||(v.finishing?'The print is almost finished.':''))}>${ic('pause')}Pause</button>`:'')+`<button class="b stop" data-a="stop" ${grey(own.stopping?off:'')}>${ic('square')}Stop</button>`);
  }
  { const b=$('#acts [data-a=again]'); if(b) lock(b,v.lock) }
  $('#job').classList.toggle('plain',plain);
  html('#more',`<div>${more()}</div>`);
  if($('#what').title!==long) $('#what').title=long;
  $('#fill').style.width=fill+'%'; text('#state',state+((p=='print'||p=='pause')&&!j&&!own.job&&!own.stopping&&!own.pausing&&!own.resuming&&!own.homing&&!v.busy&&view!='status'?' '+Math.floor(fill+1e-6)+'%':''),(p=='ready'||p=='ended')&&tint=='ok'?'muted':tint); $('#fill').style.background=`var(--${bar||tint})`;
  // control
  const n=Math.max(0,v.sel), h=v.heads[n], ok=v.ready;
  text('#bed b',heat(...v.bed),warm(...v.bed)); $('#box').hidden=!v.box; if(v.box) text('#box b',heat(...v.box,'box'),warm(...v.box,'box')); text('#noz span','Toolhead '+n); $('#noz span').dataset.short='T'+n; text('#noz b',heat(h.now,h.to,h.n),warm(h.now,h.to,h.n)); for(const e of [$('#bed'),$('#box'),$('#noz')]){ lock(e,!ok?v.lock:v.work&&!v.live||v.stirs?v.lock:''); e.classList.toggle('read',ok&&!!e.dataset.why) }
  // A job holds the printer's commands, so heat off or a new temperature would only come after it
  lock($('#cool'),v.live?'The print needs the heaters. Stop the print first.':v.lock||(v.bed[1]||v.box&&v.box[1]||v.heads.some(h=>h.to)?'':'No heater is on.')); $('#light').setAttribute('aria-checked',v.light); lock($('#light'),ok?'':v.lock);
  $('#tA').setAttribute('aria-selected',tab.at=='adj'); $('#tM').setAttribute('aria-selected',tab.at=='mov'); $('#adj').hidden=tab.at!='adj'; $('#mov').hidden=tab.at!='mov';
  slider('speed',Math.round(v.speed*100)); slider('fan',Math.round(v.fan*100)); const wait=!v.runs&&!!v.lock; $('#fan').disabled=!ok||wait; $('#speed').disabled=!v.live;
  text('#zo',(v.fine.z>.0005?'+':v.fine.z<-.0005?'−':'')+Math.abs(v.fine.z).toFixed(2)+' mm'); const most=`${v.fine.most.toFixed(2)} mm is the limit.`, idle=!ok?v.lock:v.live?'':'Available during a print.'; lock($('#zd'),idle||(v.fine.z-.02<-v.fine.most-.0005?most:'')); lock($('#zu'),idle||(v.fine.z+.02>v.fine.most+.0005?most:'')); text('#adjWhy',!ok?'':wait?'Unavailable while printer is operating':v.live?'':'Speed and height are available during a print');
  const can=v.free&&v.homed;
  $$('[data-m]').forEach(e=>lock(e,can?'':v.lock||'Home the axes first.')); lock($('#home'),v.lock||(v.live?'You cannot home the axes while a print is paused.':'')); { const first=!v.homed&&!v.live&&!own.homing&&v.free; $('#toHome').hidden=!first; $('#sizes').hidden=first }
  const pos=(s.gcode_move||{}).gcode_position||[0,0,0], at3=i=>own.goal&&own.goal[i]!=null?own.goal[i]:pos[i];
  text('#movWhy',!ok?'':v.runs?'Pause the print to move':own.homing?'Homing':v.lock?'Unavailable while printer is operating':!v.homed?(v.live?'The axes are not homed':'Home the axes first'):`X ${Math.round(at3(0))}\u2003Y ${Math.round(at3(1))}`.replace(/-/g,'\u2212'),'why '+(!v.homed||own.homing?'hot':'muted'));
  lock($('#opts'),ok?'':v.lock);
  text('#gap',v.homed?Math.round(at3(2)*10)/10+' mm':'–');
  $$('#sizes button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.n==size));
  // filament
  text('#filNote',!ok?'':!fil?'Colours are not known yet':v.runs?'Pause the print to load or unload':v.heads.some(h=>h.loose)?(l=>l.length>1?'Pull the unloaded filament out':`T${l[0].n} unloaded. Pull the filament out`)(v.heads.filter(h=>h.loose)):v.lock?'Unavailable while printer is operating':byTouch('Click a toolhead to load, unload or edit'));
  $$('.h').forEach((e,n)=>{
    const h=v.heads[n], full=h.state!=0&&(h.state!=4||h.inside), put=(q,x,at='innerHTML')=>{const k=n+q;if(last[k]!==x){last[k]=x;e.querySelector(q)[at]=x}};
    const on=n==v.sel&&ok, low=(v.ahead.low||[]).some(x=>(x&&x.head!=null?x.head:x)===n);
    e.classList.toggle('on',on); put('.sp',spool(h.c,full));
    const dot=e.querySelector('.dot'), d='dot'+(h.push||h.loose?' push':h.state==1||h.state==3?' ring':''); if(dot.className!==d) dot.className=d; dot.hidden=!full||h.state==4;
    put('.mat',full?h.type||'\u00a0':'\u00a0','textContent'); put('.gr',h.left==null?'\u00a0':Math.round(h.left)+' g','textContent'); e.querySelector('.gr').classList.toggle('hot',low); put('.path',tube(h));
    const g=e.querySelector('.deg'); put('.deg',PHONE.matches?heat(h.now):heat(h.now,h.to,n),'textContent'); g.className='deg '+warm(h.now,h.to,n);
    put('.st',h.takes?({waiting:'Waiting',back:'Going back'}[h.tube.state]||'Feeding'):h.tube&&h.tube.state=='stuck'?'Stuck':low&&v.live?'Low':on?(n?'Selected':'In use'):p=='print'&&n===v.ahead.next_head?'Next':n===v.carried?'On carriage':'','textContent'); e.querySelector('.st').classList.toggle('bad',low&&v.live||!!h.tube&&h.tube.state=='stuck');
    e.setAttribute('aria-label',`Toolhead ${n}, ${h.maker} ${h.type}, ${['empty','not loaded','loaded','AFS empty',''][h.state]}, ${heat(h.now,h.to,n)}`);
  });
  text('#news',v.news?String(v.news):''); $('#news').hidden=!v.news; if(!tabbed('messages')) html('#bell2',ic('bell')+(v.news?`<span class="count">${v.news}</span>`:'')); $('#bell2').style.width=v.news?'66px':''; lock($('#files2'),online?'':v.lock); if(view=='files') marks(); if(view=='messages') msgsDraw(); if(view=='files'&&online&&!list&&!listWhy) readFiles();
  { const n=(s.maintenance||{}).jobs; dueJobs=n?Object.values(n).filter(j=>j&&j.state=='due'&&!j.postponed).map(j=>j.title||''):[] }
  note(); if(dlg.open&&live) live(); callPerson(); renewNow();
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
    fault=()=>failed(kind=='load'?'Loading did not finish':'Unloading did not finish')(e); if(n) fault();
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
  if(((s.filament_steps||{}).commands||[]).includes('FILAMENT_AT_NOZZLE')&&(s.filament_steps.at_nozzle||[])[0]!==true) say('Toolhead 0 was not marked as loaded',gcode('FILAMENT_AT_NOZZLE HEAD=0 VALUE=1'));
}
// The ends of X are different for each toolhead. The printer gives the live ends in the carriage's own numbers, so they are changed into
// the numbers of the selected toolhead. -11 and 370 are the parking places just before the frame
function xRange(max){
  const a=s.axis_limit||{}, g=s.gcode_move||{}; if(!num(a.X_min)||!num(a.X_max)||!g.position||!g.gcode_position) return [0,max];
  const off=g.position[0]-g.gcode_position[0]; return [Math.ceil(Math.max(-11,a.X_min)-off),Math.floor(Math.min(370,a.X_max)-off)];
}
function move(i,d){
  if(!v.free||!v.homed) return; const pos=(s.gcode_move||{}).gcode_position||[0,0,0], max=(s.toolhead||{}).axis_maximum||[304,295,340], by=d*size;
  own.goal=own.goal||[]; const now=own.goal[i]!=null?own.goal[i]:pos[i], [least,most]=i==2?[size>1?1:0,max[2]]:i?[0,Math.min(295,max[1])]:xRange(max[0]);
  // Up to the edge and no further. At the back it stops before the docks. A big step stops 1 mm above the bed
  const to=by<0?Math.min(now,Math.max(least,now+by)):Math.max(now,Math.min(most,now+by)), step=Math.round((to-now)*1000)/1000;
  if(Math.abs(step)<.001) return;
  own.goal[i]=to; own.moved=Date.now(); clearTimeout(own.settle); own.settle=setTimeout(()=>{own.goal=null;later()},2500);
  say('The printer did not move',gcode(`SAVE_GCODE_STATE NAME=_m1d_page\nG91\nG1 ${'XYZ'[i]}${step} F${i==2?900:6000}\nRESTORE_GCODE_STATE NAME=_m1d_page`)); draw();
}

// ---------- colours ----------
// The names and the comparison are the ones of the touchscreen, so both show and choose the same
const rgb=c=>[1,3,5].map(i=>parseInt(c.substr(i,2),16)/255);
function colourName(c){
  const [r,g,b]=rgb(c), most=Math.max(r,g,b), least=Math.min(r,g,b), d=most-least, l=(most+least)/2;
  if(d<.08||l>.9&&d<.14) return l>.9?'White':l>.68?'Light grey':l>.3?'Grey':l>.14?'Dark grey':'Black';
  const h=60*(most===r?((g-b)/d+6)%6:most===g?(b-r)/d+2:(r-g)/d+4), full=d/(1-Math.abs(2*l-1));
  if(l<.1) return 'Black';
  if(h>=12&&h<48&&(l<.4||full<.45)) return l>.75?'Beige':l>.55?'Light brown':'Brown';
  const n=h<12||h>=345?(l>.7?'Pink':'Red'):h<42?'Orange':h<70?'Yellow':h<165?'Green':h<195?'Turquoise':h<250?'Blue':h<320?'Purple':'Pink';
  return ['Pink','Yellow','Orange'].includes(n)?n:l>.72?'Light '+n.toLowerCase():l<.24?'Dark '+n.toLowerCase():n;
}
const apart=(a,b)=>{ const x=rgb(a), y=rgb(b); return Math.sqrt(x.reduce((s,q,i)=>s+(q-y[i])**2,0)/3) };
// CIEDE2000: how different a person sees two colours. 16 or less is the same colour for the printer's own screen
function lab(c){ const [r,g,b]=rgb(c).map(x=>x>.04045?((x+.055)/1.055)**2.4:x/12.92), f=t=>t>216/24389?Math.cbrt(t):(24389/27*t+16)/116,
  x=f((.4124564*r+.3575761*g+.1804375*b)/.95047), y=f(.2126729*r+.7151522*g+.072175*b), z=f((.0193339*r+.119192*g+.9503041*b)/1.08883); return [116*y-16,500*(x-y),200*(y-z)] }
function seenApart([L1,a1,b1],[L2,a2,b2]){
  const R=Math.PI/180, C=(Math.hypot(a1,b1)+Math.hypot(a2,b2))/2, G=.5*(1-Math.sqrt(C**7/(C**7+25**7))), x1=a1*(1+G), x2=a2*(1+G), C1=Math.hypot(x1,b1), C2=Math.hypot(x2,b2);
  const hue=(x,y)=>x||y?(Math.atan2(y,x)/R+360)%360:0, h1=hue(x1,b1), h2=hue(x2,b2), none=!C1||!C2, dh=none?0:Math.abs(h2-h1)<=180?h2-h1:h2>h1?h2-h1-360:h2-h1+360;
  const dH=2*Math.sqrt(C1*C2)*Math.sin(dh/2*R), L=(L1+L2)/2, M=(C1+C2)/2, H=none?h1+h2:Math.abs(h1-h2)<=180?(h1+h2)/2:h1+h2<360?(h1+h2+360)/2:(h1+h2-360)/2;
  const T=1-.17*Math.cos((H-30)*R)+.24*Math.cos(2*H*R)+.32*Math.cos((3*H+6)*R)-.2*Math.cos((4*H-63)*R), SL=1+.015*(L-50)**2/Math.sqrt(20+(L-50)**2), SC=1+.045*M, SH=1+.015*M*T;
  const RT=-Math.sin(60*Math.exp(-(((H-275)/25)**2))*R)*2*Math.sqrt(M**7/(M**7+25**7)), l=(L2-L1)/SL, c=(C2-C1)/SC, h=dH/SH; return Math.sqrt(l*l+c*c+h*h+RT*c*h);
}
const alike=(a,b)=>seenApart(lab(a),lab(b))<=16;
// ---------- windows ----------
const dlg=$('#dlg'); let redo=null, live=null;
function open(h,acts={},re=null){ dlg.className=''; dlg.innerHTML=h; dlg.acts=acts; redo=re; live=null; if(!dlg.open) dlg.showModal(); dlg.focus() }
const close=()=>{ redo=null; live=null; setup=null; if(dlg.open) dlg.close() };
const top=(t,x='')=>`<div class="dh">${x}<h2>${t}</h2><button class="b sq" data-d="close" aria-label="Close">${ic('x')}</button></div>`;
function sure(t,why,yes,f,can=()=>true,kind='stop'){ open(`${top(t)}<p class="muted">${why}</p><div class="two"><button class="b" data-d="close">Go back</button><button class="b ${kind}" data-d="yes">${yes}</button></div>`,{yes(){ if(!can()) return close(); close(); f() }}); live=()=>{ if(!can()) close() } }
function temp(title,get,put,max,pre){
  let x=clamp(Math.round(get()[1]||pre[1]),0,max);
  open(`${top(title)}<p class="muted" style="text-align:center" id="tN"></p><div class="big"><button class="b sq" data-d="less" aria-label="5 less">${ic('minus')}</button><strong id="tV"></strong><button class="b sq" data-d="more" aria-label="5 more">${ic('plus')}</button></div><div class="pre">${pre.map(y=>`<button class="b" data-d="p${y}">${y}°</button>`).join('')}</div><div class="two"><button class="b" data-d="off" id="tO">Turn off</button><button class="b main" data-d="go" id="tG"></button></div>`,
    Object.assign({less(){x=Math.max(30,x-5)},more(){x=Math.min(max,x+5)},off(){put(0);close()},go(){put(x);close()}},Object.fromEntries(pre.map(y=>['p'+y,()=>{x=y}]))));
  live=()=>{ const [now,to]=get(); text('#tN','Now '+heat(now,to)); text('#tV',x+'°'); text('#tG',`${x==Math.round(to)?'Keep at':x>now?'Heat to':'Cool to'} ${x}°`); lock($('#tO'),to?'':'The heater is already off.'); const no=!v.ready||v.work&&!v.live||v.stirs?v.lock:''; lock($('#tG'),no); if(no&&to) lock($('#tO'),no) }; live();
}
const headTemp=n=>{ const h=v.heads[n], y=TEMPS[h.kind]||[200,220], pre=[...new Set([y[0],h.max||y[1],240,200])].slice(0,3).sort((a,b)=>a-b); temp('Toolhead '+n,()=>[v.heads[n].now,v.heads[n].to],t=>setHead(n,t),280,pre) };
function head(n){
  const facts=()=>{ const h=v.heads[n], full=h.state!=0&&(h.state!=4||h.inside);
    const T='toolhead '+n, wayIn=h.takes?`The AFS is taking in the filament for ${T}. Wait until it is ready.`:'';
    const why=v.lock?v.lock:wayIn?wayIn:h.tube&&h.tube.state=='stuck'?'The filament is not moving. Check the spool.':h.endIn?'Unloaded. The end is still in the toolhead.':!h.told||h.type=='N/A'||!h.max?'Set the filament type first in Edit filament.':h.state==3?`The AFS is empty for ${T}. Unload the old filament first.`:h.loose?'Unloaded. Pull the filament out.':h.piece?'Check toolhead 0 for a piece of filament.':h.state==0?(n?'Put filament into the AFS first.':'Put the filament into the sensor.'):h.unsure?'The filament may not be loaded.':h.push?(h.inside?'The filament is not loaded yet.':'Push the filament into the toolhead.'):'';
    const able=v.free&&h.told&&h.type!='N/A'&&h.max>0, load=able&&!h.loose&&h.state!=2&&h.state!=3&&(h.state!=0||!n)&&!h.takes, unload=able&&!h.loose&&!h.endIn&&!h.takes&&(h.state==2||h.inside||h.unsure||n>0&&h.state==1);
    const need=h.needs!=null&&v.live?h.needs:null;
    $('#hS').innerHTML=spool(h.c,full);
    $('#hF').innerHTML=`<dt>Filament</dt><dd>${h.told?esc(`${h.maker} ${h.type}`):'Not set'}</dd>${h.left!=null?`<dt>Remaining filament</dt><dd>${Math.round(h.left)} g</dd>`:''}${h.state==4?'':`<dt>State</dt><dd>${h.push&&!h.inside?'Push it in':h.loose||h.endIn?'Unloaded':h.tube?({waiting:'Waiting for the AFS',back:'Winding the filament back',moving:'Feeding into the AFS'+(h.tube.total>0?' '+clamp(Math.round(100*h.tube.distance/h.tube.total),0,100)+'%':''),stuck:'Not moving'}[h.tube.state]||'Ready to load'):['Empty','Not loaded','Loaded','AFS empty'][h.state]}</dd>`}<dt>Temperature</dt><dd class="${warm(h.now,h.to,h.n)}">${heat(h.now,h.to,h.n)}</dd>${h.fan==null?'':`<dt>Nozzle fan</dt><dd>${h.fan>0?Math.round(h.fan*100)+'%':'Off'}</dd>`}${need!=null?`<dt>Needed for this print</dt><dd ${h.left!=null&&h.left<need?'class="bad"':''}>${Math.round(need*10)/10} g</dd>`:''}`;
    const said=why||(h.state==2?'':'You cannot do this now.');
    lock($('#hL'),load?'':h.state==2&&!v.lock?`Toolhead ${n} is already loaded.`:said); lock($('#hU'),unload?'':h.state==0&&!v.lock?`Toolhead ${n} has no filament to unload.`:said||'You cannot do this now.'); lock($('#hT'),!v.ready||v.work&&!v.live||v.stirs?v.lock:''); lock($('#hE'),!v.known?v.lock:(CAN_SAVE&&!v.runs?!filWs:!s.print_ahead)?'The filament service is not responding.':''); text('#hW',filWs?why:'The filament service is not responding.');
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
// The custom colours of the user. The touchscreen shows the same list: the newest first
const COLOURS_KEPT=12, readColours=l=>[...new Set((Array.isArray(l)?l:[]).map(c=>/^#[0-9a-f]{6}$/i.test(String(c))?String(c).slice(1).toLowerCase():'').filter(Boolean))].slice(0,COLOURS_KEPT);
let ownColours=[];
// Reads the list again before it writes, because the touchscreen can have a new colour
async function changeColours(f){
  const now=readColours((await rpc('server.database.get_item',{namespace:'m1d_screen',key:'own_colours'}).catch(e=>{ if(/not found|404/i.test(e.message)) return {}; throw e })).value), next=f(now).slice(0,COLOURS_KEPT);
  await rpc('server.database.post_item',{namespace:'m1d_screen',key:'own_colours',value:next.map(c=>'#'+c)}); ownColours=next;
}
const keepColour=c=>SW.includes(c)?Promise.resolve():changeColours(l=>[c,...l.filter(x=>x!==c)]), dropColour=c=>changeColours(l=>l.filter(x=>x!==c));
const toHsv=c=>{ const [r,g,b]=[0,2,4].map(i=>parseInt(c.slice(i,i+2),16)/255), m=Math.max(r,g,b), d=m-Math.min(r,g,b); return [d?((m==r?(g-b)/d:m==g?(b-r)/d+2:(r-g)/d+4)*60+360)%360:0,m?d/m:0,m] };
const fromHsv=(h,s,v)=>[5,3,1].map(n=>{ const k=(n+h/60)%6; return Math.round(255*(v-v*s*Math.max(0,Math.min(k,4-k,1)))).toString(16).padStart(2,'0') }).join('');
// One colour, three ways to choose it: a wheel, sliders, or the code from the maker of the filament
let way='wheel';
function pickColour(start,use,back){
  let [h,s,b]=toHsv(start), code=start, busy=false;
  const WAYS=[['wheel','Wheel'],['sliders','Sliders'],['code','Code']], bar=(k,n,max)=>`<label class="hsv" for="p${k}">${n}</label><input type="range" class="tint" id="p${k}" min="0" max="${max}">`;
  open(`<div class="dh"><h2>Custom Colour</h2><button class="b sq" data-d="cancel" aria-label="Back">${ic('x')}</button></div><div class="tabs" role="tablist">${WAYS.map(w=>`<button role="tab" data-d="${w[0]}">${w[1]}</button>`).join('')}</div>
  <div class="pick"><div class="seen"><i id="pNow"></i><b id="pHex"></b></div><div class="ways">
  <div data-w="wheel"><div id="wheel" tabindex="0" role="slider" aria-label="Colour and strength. Use the arrow keys." aria-valuemin="0" aria-valuemax="359"><u></u><i></i></div>${bar('W','Brightness',100)}</div>
  <div data-w="sliders">${bar('H','Colour',359)}${bar('S','Strength',100)}${bar('B','Brightness',100)}</div>
  <div data-w="code"><label class="hsv" for="pC">Colour code</label><input id="pC" maxlength="7" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="#32FF00"><p class="why muted" id="pWhy"></p></div></div></div>
  <div class="two"><button class="b" data-d="cancel">Cancel</button><button class="b main" data-d="use" id="pUse">Use this colour</button></div>`,
    {cancel(){ if(!busy) back() },async use(){ if(busy||!code) return; busy=true; mark(); const c=code; try{ await keepColour(c) }catch(e){ busy=false; use(c); if(online){ failed('The colour was not added to Your Colours')(e); redo=()=>use(c) } return } busy=false; use(c) },
     ...Object.fromEntries(WAYS.map(w=>[w[0],()=>{ way=w[0]; if(way=='code') put(); mark(); if(way=='code'&&!PHONE.matches) $('#pC').focus() }]))},()=>{ if(!busy) back() });
  const W=$('#wheel'), put=()=>{ $('#pC').value='#'+(code||fromHsv(h,s,b)).toUpperCase() };
  const mark=()=>{ if(!$('#pNow')) return; const full=fromHsv(h,s,1), c=code||fromHsv(h,s,b); dlg.querySelectorAll('[data-w]').forEach(e=>e.hidden=e.dataset.w!=way); dlg.querySelectorAll('[role=tab]').forEach(e=>e.setAttribute('aria-selected',e.dataset.d==way));
    $('#pNow').style.background='#'+c; text('#pHex',code?'#'+code.toUpperCase():'–'); W.querySelector('u').style.opacity=1-b; const a=h*Math.PI/180, k=W.querySelector('i'); k.style.left=50+50*s*Math.cos(a)+'%'; k.style.top=50+50*s*Math.sin(a)+'%'; k.style.background='#'+c; W.setAttribute('aria-valuenow',Math.round(h)); W.setAttribute('aria-valuetext','#'+c);
    const set=(q,x,l)=>{ const e=$(q); if(document.activeElement!==e||+e.value!==Math.round(x)) e.value=Math.round(x); e.style.setProperty('--tint',`linear-gradient(90deg,${l})`) };
    set('#pW',b*100,`#000,#${full}`); set('#pB',b*100,`#000,#${full}`); set('#pS',s*100,`#${fromHsv(h,0,b)},#${fromHsv(h,1,b)}`); set('#pH',h,'#f00,#ff0,#0f0,#0ff,#00f,#f0f,#f00');
    text('#pWhy',code?'Many makes show this code on their website or on the box.':'Type six characters: 0 to 9 and A to F.'); lock($('#pUse'),code?'':'The colour code is not complete.'); $('#pUse').disabled=busy; text('#pUse',busy?'Saving':'Use this colour') };
  const now=()=>{ code=fromHsv(h,s,b); mark() };
  // A new hue on black or white would show nothing
  const seen=()=>{ if(b<.05) b=1 };
  const at=e=>{ const r=W.getBoundingClientRect(), x=(e.clientX-r.left)/r.width*2-1, y=(e.clientY-r.top)/r.height*2-1; h=(Math.atan2(y,x)*180/Math.PI+360)%360; s=Math.min(1,Math.hypot(x,y)); seen(); now() };
  W.onpointerdown=e=>{ e.preventDefault(); W.focus({preventScroll:true}); try{ W.setPointerCapture(e.pointerId) }catch(x){} W.held=true; at(e) }; W.onpointermove=e=>{ if(W.held) at(e) }; W.onpointerup=W.onpointercancel=W.onlostpointercapture=()=>{ W.held=false };
  W.onkeydown=e=>{ const k={ArrowLeft:[-4,0],ArrowRight:[4,0],ArrowUp:[0,.04],ArrowDown:[0,-.04]}[e.key]; if(!k) return; e.preventDefault(); h=(h+k[0]+360)%360; s=clamp(s+k[1],0,1); seen(); now() };
  $('#pW').oninput=$('#pB').oninput=e=>{ b=e.target.value/100; now() }; $('#pS').oninput=e=>{ s=e.target.value/100; seen(); now() }; $('#pH').oninput=e=>{ h=+e.target.value; if(s<.05) s=1; seen(); now() };
  $('#pC').oninput=e=>{ let x=e.target.value.trim().replace(/^#/,'').toLowerCase(); if(/^[0-9a-f]{3}$/.test(x)&&e.inputType=='insertFromPaste') x=[...x].map(y=>y+y).join(''); code=/^[0-9a-f]{6}$/.test(x)?x:''; if(code) [h,s,b]=toHsv(code); mark() };
  $('#pC').onkeydown=e=>{ if(e.key=='Enter'&&code){ e.preventDefault(); $('#pUse').click() } };
  put(); mark();
}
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
  const h=v.heads[n], is={maker:h.maker,type:h.type,c:plain(h.c),left:h.weight==null?'':String(Math.round(h.weight))}, d={...is}, locked=()=>!CAN_SAVE||v.runs; let busy=false, shown='';
  const changed=()=>['maker','type','c','left'].some(k=>d[k]!==is[k]);
  const back=()=>{ if(busy) return; if(changed()) ask(); else head(n) };
  const save=async()=>{
    if(busy||!changed()) return; d.maker=makeNamed(d.maker); if(!d.maker||!d.type) return; busy=true; mark();
    const filamentToo=['maker','type','c'].some(k=>d[k]!==is[k]), own1=SOVOLS.includes(d.maker)?'':d.maker, x=[],
      kind=d.type===is.type&&h.kind||told(d.type)||h.kind||d.type, keepMake=own1?`${own1}/${kind}/${d.c}`:'', keepType=d.type===kind?'':`${d.type}/${kind}/${d.c}`, saved=k=>String(vars()[k+n]||''); let title='The filament was not saved';
    try{
      if(filamentToo&&locked()) throw Error('Pause the print to change make, type or colour.');
      if(filamentToo){
        const was=fil[n]||{}, temps=kind===h.kind&&+was.temperature_max?[+was.temperature_min||TEMPS[kind]?.[0]||190,+was.temperature_max]:TEMPS[kind]||[190,220];
        await filSave(n,{type:kind,c:d.c,supplier:own1?'Generic':d.maker,temps}); title='Only some changes were saved';
        x.push(`SAVE_VARIABLE VARIABLE=head_maker_t${n} VALUE='"${keepMake}"'`); if(saved('head_type_t')!==keepType) x.push(`SAVE_VARIABLE VARIABLE=head_type_t${n} VALUE='"${keepType}"'`);
        if(own1&&!MAKERS.includes(own1)&&!ownMakers().includes(own1)) x.push(`SAVE_VARIABLE VARIABLE=head_makers_own VALUE='"${[...ownMakers(),own1].slice(-40).join('/')}"'`);
      }
      if(d.left!==is.left&&s.print_ahead) x.push(`SPOOL_LEFT HEAD=${n} GRAMS=${d.left===''?'OFF':+d.left}`);
      if(x.length){ await gcode(x.join('\n'));
        // Klipper sends its new values a moment later
        const kept=()=>{ const l=v.heads[n].weight; return (!filamentToo||saved('head_maker_t')===keepMake&&saved('head_type_t')===keepType)&&(d.left===is.left||(d.left===''?l==null:l!=null&&Math.abs(l-d.left)<1)) };
        for(let i=0;i<12&&!kept();i++){ await pause(250); draw() }
        if(!kept()) throw Error(filamentToo?'The printer did not save the make, type or grams.':'The printer did not save the grams.') }
      busy=false; draw(); head(n);
    }catch(e){ busy=false; if(!online) mark(); failed(title)(e) }
  };
  const ask=()=>open(`${top('Save the changes?')}<p class="muted">You changed the filament of toolhead ${n}.</p><div class="two"><button class="b" data-d="no">Discard</button><button class="b main" data-d="yes">Save</button></div>`,{yes(){show();save()},no(){head(n)}},()=>show());
  const opts=(l,x)=>(l.includes(x)||!x?l:[x,...l]).map(y=>`<option ${y===x?'selected':''}>${esc(y)}</option>`).join('');
  const mark=()=>{ if(!$('#edSave')) return; const c=changed(); $('#edSave').className='b '+(c?'main':'wait'); $('#edSave').disabled=busy; text('#edSave',busy?'Saving':'Save'); $('#edS').innerHTML=spool('#'+d.c,true); $('#edR').hidden=locked()||!ownColours.includes(d.c); if($('#edL')) $('#edL').hidden=d.left!==''; dlg.querySelectorAll('[data-c]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.c==d.c)) };
  const swatch=c=>`<button data-c="${c}" style="background:#${c}" aria-label="Colour ${c}"></button>`, mine=()=>{ if(!$('#edY')) return; shown=ownColours.join(); $('#edY').innerHTML=ownColours.map(swatch).join(''); $('#edY').hidden=$('#yT').hidden=!ownColours.length; if(locked()) $('#edY').querySelectorAll('button').forEach(b=>b.disabled=true); mark() };
  const show=()=>{ open(`<div class="dh"><svg viewBox="0 0 64 60" width="64" id="edS"></svg><h2>Edit Toolhead ${n}</h2><button class="b sq" data-d="back" aria-label="Back">${ic('x')}</button></div>
  <div class="ed"><label for="edM">Make</label><select id="edM">${opts(makeList(),d.maker)}<option value="+">Other name</option></select><input id="edN" maxlength="20" aria-label="Name of the make" placeholder="Name of the make" hidden style="grid-column:2"><label for="edT">Type</label><select id="edT">${opts(typeList(),d.type=='N/A'?'':d.type)}</select><span>Colour</span><div class="full"><p class="muted grp" id="yT">Your Colours</p><div class="sws" id="edY"></div><p class="muted grp">Standard Colours</p><div class="sws">${SW.map(swatch).join('')}</div><div class="cus"><button class="b" id="edC" data-d="mix">Custom Colour</button><button class="b" id="edR" data-d="drop" hidden>Remove</button></div></div>${s.print_ahead?`<label for="edG">Remaining, in grams</label><div class="full"><div class="amt"><input type="number" id="edG" inputmode="numeric" min="0" max="5000" placeholder="Not set" value="${d.left}"><button class="b" data-d="g">Clear</button></div><div class="amt">${[1000,750,500,250].map(g=>`<button class="b" data-d="g${g}">${g} g</button>`).join('')}</div><p class="muted grp" id="edL">The printer does not warn you when filament is low.</p></div>`:''}</div>
  ${locked()?`<p class="why muted">${CAN_SAVE?'Pause the print to change make, type or colour.':'Change the make, type and colour on the touchscreen.'}</p>`:''}<div class="two"><button class="b" data-d="back">Back</button><button class="b" id="edSave" data-d="save">Save</button></div>`,{back,save,mix(){ if(!locked()&&!busy) pickColour(d.c||'32ff00',c=>{ d.c=c; show() },show) },drop(){ const c=d.c; if(busy) return; dropColour(c).then(mine,e=>{ if(online){ failed('The colour was not removed')(e); redo=show } }) },
    ...Object.fromEntries(['',1000,750,500,250].map(g=>['g'+g,()=>{ d.left=String(g); $('#edG').value=d.left; mark() }]))},back); mine();
  if(!d.type||d.type=='N/A') $('#edT').selectedIndex=-1;
  $('#edM').onchange=e=>{const o=e.target.value=='+';$('#edN').hidden=!o;d.maker=o?$('#edN').value:e.target.value;if(o)$('#edN').focus();mark()}; $('#edN').oninput=e=>{d.maker=e.target.value;mark()}; $('#edT').onchange=e=>{d.type=e.target.value;mark()};
  if($('#edG')) $('#edG').oninput=e=>{d.left=e.target.value===''?'':String(clamp(Math.round(+e.target.value||0),0,5000));mark()}; dlg.querySelectorAll('.sws').forEach(l=>l.onclick=e=>{if(e.target.dataset.c){d.c=e.target.dataset.c;mark()}}); if(locked()){ ['#edM','#edT','#edC'].forEach(q=>$(q).disabled=true); dlg.querySelectorAll('[data-c]').forEach(b=>b.disabled=true) } mark(); live=()=>{ if(ownColours.join()!==shown) mine() } };
  show(); readT0();
}
// ---------- before a print: the file, its filaments, the toolheads ----------
// The three steps of the touchscreen, with its rules, so that both choose the same toolheads and send the same commands.
// The numbers in a file are toolheads (direct: SovolSlicer sent it, and its commands say MAP=0) or the filaments of the slicer
// (an exported file). In a direct file "filament_map" says which toolhead each filament is for
const SAME=[0,1,2,3,4,5,6];
async function readPart(file,range){
  const stop=new AbortController, t=setTimeout(()=>stop.abort(),10000);
  try{ const r=await fetch('/server/files/gcodes/'+file.split('/').map(encodeURIComponent).join('/'),{headers:{Range:'bytes='+range},cache:'no-store',signal:stop.signal});
    // 200 is the full file. That is good for a small file only
    const n=+r.headers.get('content-length'); if(r.status!=206&&!(r.status==200&&n>0&&n<=65536)){ stop.abort(); return '' } return await r.text() }catch(e){ return '' }finally{ clearTimeout(t) }
}
async function readNeeds(file,m){
  const t=await readPart(file,'-60000'), one=r=>{ const x=r.exec(t); return x?x[1].trim():'' }, list=x=>x?x.split(/[,;]/).map(Number):[];
  const grams=list(one(/^; filament used \[g\] = ([0-9., ]+)/m)); if(!grams.length) return null;
  const f={grams,mm:list(one(/^; filament used \[mm\] = ([0-9., ]+)/m)),map:list(one(/^; filament_map = ([0-9, ]+)/m)),mode:one(/^\s*;\s*print_mode = ([a-zA-Z_-]+)/m),main:+one(/^\s*;\s*Selected extruder:\s*T(\d)/m)||0,
    colours:(one(/^\s*;\s*extruder_colour\s*=\s*(.+)/m)||one(/^\s*;\s*filament_colour\s*=\s*(.+)/m)).split(';').map(c=>'#'+(plain(c)||'000000')),types:one(/^\s*;\s*filament_type\s*=\s*(.+)/m).split(';').map(x=>x.trim()),nozzle:parseFloat(one(/^\s*;\s*nozzle_diameter\s*=\s*(\d+\.?\d*)/m))||0,direct:null};
  const r=/^\s*;\s*model_range_all\s*min=(-?[\d.]+),(-?[\d.]+),-?[\d.]+\s*max=(-?[\d.]+),/m.exec(t); f.range=r?[+r[1],+r[3]]:null;
  f.layers=+one(/^; total layers count = (\d+)/m)||0; f.layer=+one(/^; layer_height = ([0-9.]+)/m)||0;
  const from=+m.gcode_start_byte||0, first=/(?:^|\n)[ ]*(?:_T_INNER [^\n;]*?\bT=|T)[0-6](?![0-9A-Za-z_])([^\n;]*)/.exec(await readPart(file,`${from}-${from+40000}`)); if(first) f.direct=/MAP=0/.test(first[1]);
  return f;
}
const inUse=n=>{ const l=vars().active_nozzles; return !Array.isArray(l)||l.length!=7||!!l[n] };
// Is this toolhead right for a type in a file: the slicer knows the type of Sovol's program, or the name itself. A type that is told
// as one that only needs a similar temperature fits its own name and no other
function fits(h,t){ const o=ownType(h.type), p=flat(o?o.like:h.type); if(flat(h.type)===flat(t)||/^tpu/.test(p)&&flat(t)=='tpu') return true; return h.kind===t&&(p===flat(t)||!/^(hips|pp|pctg|petcf|pva|bvoh|plasupport)$/.test(p)) }
let setup=null;
async function askPrint(file,back){
  const q=setup={file,back,m:{},f:null,read:false,map:SAME,base:SAME,touched:false,proposed:false,step:1,pick:-1,chosen:-1,making:'',used:[],to:SAME}; shown='';
  const mine=()=>setup===q;
  stepsOpen(); q.m=await rpc('server.files.metadata',{filename:file}).catch(()=>({})); if(!mine()) return; stepsDraw();
  let f=await readNeeds(file,q.m); if(!mine()) return; if(!f||f.direct===null){ const g=await readNeeds(file,q.m); if(!mine()) return; f=g||f }
  q.f=f; q.read=true; if(f) learn(q); propose(); stepsDraw();
}
// What the file wants, by its own numbers: colour, type and grams
function learn(q){
  const f=q.f, amount=i=>(f.mm.length?f.mm:f.grams)[i]>0; q.pair=/^(MIRROR|COPY)_PRINT$/.test(f.mode); q.several=!q.pair&&f.mode!='SINGLE_NOZZLE_PRINT';
  q.to=f.direct!==false&&f.map.length===f.grams.length&&f.map.every(n=>n>=1&&n<=7)?f.map.map(n=>n-1):SAME; q.want=[];
  if(q.several) f.grams.forEach((g,i)=>{ const n=q.to[i]; if(amount(i)&&n!=null) q.want[n]={c:f.colours[i]||'#000000',type:f.types[i]||'',need:(q.want[n]?q.want[n].need:0)+(g>0?g:0)} });
  else{ const all=f.grams.reduce((a,b)=>a+b,0), l=f.grams.map((g,i)=>i).filter(amount), a=l.length==1?l[0]:f.main; if(!q.pair&&l.length==1&&f.main!==a&&f.main!==q.to[a]) q.odd=true;
    (q.pair&&f.main?[0,f.main]:[f.main]).forEach(n=>{ const i=q.pair?n:a; q.want[n]={c:f.colours[i]||'#000000',type:f.types[i]||'',need:all} }) }
  q.used=SAME.filter(n=>q.want[n]); q.free=!q.pair&&!!f.range&&f.range[0]>60&&f.range[1]<300;
}
const reachKnown=()=>(s.file_heads||{}).check!==undefined, unsure=q=>q.read&&(!q.f||q.f.direct===null||!!q.odd);
// The toolheads of the file stay: it is not read, or the printer has no part that writes a copy
const fixed=q=>!q.read||unsure(q)||q.f.direct&&(s.file_heads||{}).state===undefined;
// level 0 good, 1 a caution, 2 cannot print
function matchOf(q,i,n){
  const h=v.heads[n], w=q.want[i]; if(!fil) return {level:1,word:'Not known'};
  if(!fits(h,w.type)) return {level:2,word:h.type}; if(unsure(q)) return {level:1,word:'Not known'};
  if(h.state==0||h.state==4) return {level:1,word:h.state==4?'Not checked':'Empty'}; if(h.state!=2) return {level:1,word:h.state==3?'Ran out':'Not loaded'};
  if(!alike(w.c,h.c)) return {level:1,word:'Other colour'}; if(h.weight!=null&&w.need+3>h.weight) return {level:1,word:'Too little'}; return {level:0,word:'Match'};
}
const usedBy=(q,n)=>{ const i=q.used.find(i=>q.map[i]===n); return i===undefined?-1:i };
function never(q,i,n){ if(q.map[i]===n) return ''; if(!inUse(n)) return 'Disabled'; if(fil&&!fits(v.heads[n],q.want[i].type)) return 'Not '+q.want[i].type; if(n==0||i==0||q.map[i]==0){ if(q.pair) return 'T0 prints its copy'; if(!q.free) return 'Too near the side' } return '' }
// The right colour that needs a load, or new filament, is better than a different colour. If no colour is right, the nearest one is best
function cost(q,i,n){
  if(n!==i&&(!inUse(n)||(n==0||i==0)&&(q.pair||!q.free))||q.several&&n!==i&&(n==0||i==0)&&!reachKnown()) return 1e6;
  const m=matchOf(q,i,n), h=v.heads[n], w=q.want[i], ready=m.level==1&&h.state!=2&&alike(w.c,h.c);
  return (m.level==2||!inUse(n)?1000:m.level==0?0:ready?50:m.word=='Too little'?60:m.word=='Other colour'?100+Math.round(19*apart(w.c,h.c)):120)+(n===i?0:1);
}
function bestMap(q){
  const l=q.used, costs=l.map(i=>SAME.map(n=>cost(q,i,n))), at=[], taken={}; let best=1e9, found=null;
  const go=(k,sum)=>{ if(sum>=best) return; if(k===l.length){ best=sum; found=at.slice(); return } for(let j=0;j<7;j++){ const h=(l[k]+j)%7; if(!taken[h]){ taken[h]=true; at[k]=h; go(k+1,sum+costs[k][h]); taken[h]=false } } };
  go(0,0); if(!found||best>=1e6) return null;
  // The numbers that the file does not use get the toolheads that are left: Sovol's mapping needs each toolhead one time
  const m=Array(7).fill(-1); l.forEach((i,k)=>m[i]=found[k]); for(let h=0;h<7;h++) if(!m.includes(h)&&m[h]<0) m[h]=h; const rest=SAME.filter(h=>!m.includes(h)); return m.map(x=>x<0?rest.shift():x);
}
const changesOf=q=>q.used.filter(i=>q.map[i]!==i).length, mineOf=q=>q.used.filter(i=>q.map[i]!==q.base[i]).length;
// The toolheads of the file stay, unless a different toolhead matches better. A choice of the person stays too
function propose(){ const q=setup; if(!q||q.touched||q.making||q.pick>=0||q.step==3||!fil||fixed(q)||!q.used.length||!v.ready) return; const m=bestMap(q); if(m){ q.map=m; q.proposed=changesOf(q)>0 } q.base=q.map }
function pickMap(q,i,n){ const m=q.map.slice(), o=m.indexOf(n); m[o]=m[i]; m[i]=n; q.map=m; q.touched=true; q.proposed=false; if(!mineOf(q)){ q.touched=false; q.proposed=changesOf(q)>0 } }
function problemsOf(q){
  const stop=[], warn=[], size=q.f&&q.f.nozzle?q.f.nozzle.toFixed(1):'', has=fil&&fil[0]&&+fil[0].size?(+fil[0].size).toFixed(1):'', sv=vars(), on=/^(true|1)$/i.test(String(sv.continue_printing_nozzle_enabled));
  if(!q.f) return {stop,warn};
  if(size&&has&&size!==has) stop.push({title:'Wrong nozzle size',text:`The file is for ${size} mm, the printer is set to ${has} mm.`,head:-1});
  const from=q.map[q.f.main], to=+sv.continue_printing_nozzle_tgt; if(!q.several&&on&&to!==from&&num(to)){ if(!q.free&&(from==0||to==0)) stop.push({title:'T0 cannot be a backup spool here',text:q.pair?'T0 prints its own copy.':'This print reaches too close to the sides.',head:-1}); else if(!inUse(to)) stop.push({title:`T${to}, the backup spool, is disabled`,text:'Enable it on the touchscreen.',head:-1}) }
  for(const i of q.used){ const n=q.map[i], h=v.heads[n], w=q.want[i], fed=n?!!((s.auxiliary_feed||{}).switch_states||[])[(((s.auxiliary_feed||{}).nozzle_to_channel||{})[n]||n)-1]:!!(s['filament_switch_sensor nozzle_filament_0']||{}).filament_detected;
    if(!inUse(n)) stop.push({title:`T${n} is disabled`,text:fixed(q)?'Enable it on the touchscreen.':'Choose another toolhead, or enable it on the touchscreen.',head:n});
    else if(fil&&!fits(h,w.type)) stop.push({title:`T${n} has ${h.type}. The file needs ${w.type}`,text:fixed(q)?'Change the filament, or set its type.':'Choose another toolhead, or change the filament.',head:n,edit:true});
    else if(!q.several&&!fed) stop.push({title:`T${n} has no filament`,text:n?'Put filament in the AFS, then load it.':'Put filament into the sensor on the left, then load it.',head:n,load:true});
    else if(h.state!=2) warn.push({title:`T${n} ${h.unsure?'may not be loaded':['is empty','is not loaded','','has run out','has not been checked'][h.state]}`,text:h.unsure?'Load it to be sure.':h.inside?'Its filament is in, but not loaded yet.':!n?(h.state==0?'Put filament into the sensor on the left.':'Push its filament into the toolhead.'):['Put filament in the AFS first.','Its filament is in the AFS, ready to load.','','Put new filament in the AFS.','It is checked when the toolhead is fetched.'][h.state],head:n,load:h.state!=4&&h.state!=0});
    else if(fil&&!alike(w.c,h.c)) warn.push({title:`T${n} has ${colourName(h.c).toLowerCase()}. The file has ${colourName(w.c).toLowerCase()}`,text:fixed(q)?'The slicer chose this toolhead.':'Choose another toolhead, or edit its filament.',head:n,edit:true});
    if(h.weight!=null&&w.need+3>h.weight) warn.push({title:`T${n} has too little filament`,text:`The print needs ${Math.ceil(w.need)} g. The spool has ${Math.round(h.weight)} g left.`,head:n,edit:true}) }
  return {stop,warn};
}
const canPrint=(q,p)=>v.free&&!v.live&&q.read&&!q.making&&(q.used.length>0||!q.f)&&!p.stop.length;
function lineOf(q,p){ if(v.live) return ['A print is already in progress.','hot']; if(v.lock) return [v.lock,'hot']; if(!q.read) return ['Reading the file','muted']; if(unsure(q)) return ['The page cannot read which toolheads this file uses. They can be different from the ones shown here.','hot']; if(!fil) return ['The filament in the toolheads is not known.','hot'];
  if(p.stop.length) return [p.stop[0].title+'. '+p.stop[0].text,'bad']; const m=mineOf(q), c=changesOf(q); if(m) return [m==1?'You changed 1 toolhead':`You changed ${m} toolheads`,'']; if(q.proposed) return [c==1?'The printer chose 1 other toolhead':`The printer chose ${c} other toolheads`,''];
  const w=q.used.filter(i=>matchOf(q,i,q.map[i]).level>0).length; return w?[w==1?'1 toolhead to check':w+' toolheads to check','hot']:fixed(q)?[q.used.length==1?'The slicer chose the toolhead':'The slicer chose the toolheads','muted']:['Click a toolhead to change it','muted'] }
const patch=(c,x='')=>`<i class="patch ${x}" style="background:${c}${hides(c)?';box-shadow:inset 0 0 0 2px var(--frame)':''}"></i>`;
const sign=l=>`<span class="sign ${l==2?'bad':l?'hot':'ok'}">${ic(l==2?'x':l?'triangle-alert':'check')}</span>`;
const gramsOf=n=>v.heads[n].weight!=null?Math.round(v.heads[n].weight)+'\u00a0g':'';
const holds=n=>{ const h=v.heads[n]; return h.state==0?'Empty':[fil?colourName(h.c):'',h.type,gramsOf(n)].filter(Boolean).join(', ') };
let shown='';
function stepsOpen(){
  const q=setup, out=()=>{ if(q.making) return; if(q.pick>=0){ q.pick=-1; propose(); return stepsDraw() } if(q.step==3){ q.step=2; propose(); return stepsDraw() } if(q.step==2){ q.step=1; return stepsDraw() } setup=null; q.back?q.back():close() };
  const acts={back:out,leave(){ if(q.making) return; setup=null; close() },next(){ if(q.step==1){ if(!q.read) return; q.step=q.used.length?2:3 }else if(canPrint(q,problemsOf(q))) q.step=3; stepsDraw() },undo(){ Object.assign(q,{map:SAME,touched:false,proposed:false}); propose(); q.base=q.map; stepsDraw() },
    take(){ if(q.chosen>=0&&q.chosen!==q.map[q.pick]&&!never(q,q.pick,q.chosen)) pickMap(q,q.pick,q.chosen); q.pick=-1; stepsDraw() },print(){ if(canPrint(q,problemsOf(q))) beginPrint(q) },
    del(){ const n=nameOf(q.file); sure('Delete this file?',`${esc(n)}<br>You cannot undo this.`,'Delete',()=>{ setup=null; say('The file was not deleted',rpc('server.files.delete_file',{path:'gcodes/'+q.file}).then(()=>{ list=list&&list.filter(f=>f.path!==q.file); if(view=='files') filesDraw() })) },()=>!(v.live&&v.ps.filename===q.file)); redo=()=>{ stepsOpen(); stepsDraw() } },
    load(){ const n=q.map[q.pick]; setup=null; head(n) }};
  SAME.forEach(n=>{ acts['i'+n]=()=>{ if(q.used.includes(n)&&q.read){ q.pick=n; q.chosen=q.map[n]; stepsDraw() } }; acts['n'+n]=()=>{ if(!fixed(q)&&!never(q,q.pick,n)){ q.chosen=n; stepsDraw() } } });
  shown=''; open('',acts,out); dlg.classList.add('steps3'); live=()=>{ propose(); stepsDraw() }; stepsDraw();
}
function stepsDraw(){
  const q=setup; if(!q||!dlg.open||!dlg.classList.contains('steps3')) return; const p=problemsOf(q), m=q.m, f=q.f||{}, name=nameOf(q.file), time=m.estimated_time||nameTime(q.file), u=picture(q.file,m), can=canPrint(q,p), [say1,tint]=lineOf(q,p);
  const headline=(t,x)=>`<div class="dh"><button class="b sq" data-d="back" aria-label="Back" ${q.step==1&&q.pick<0&&!q.back?'hidden':''} style="margin:0">${ic('arrow-left')}</button><div><h2>${t}</h2>${x?`<p class="muted">${x}</p>`:''}</div><button class="b sq" data-d="leave" aria-label="Close">${ic('x')}</button></div>`;
  let h='';
  if(q.making) h=`<div class="making"><h2>${q.looks?'Checking the toolheads':'Preparing the file'}</h2><p class="muted">${q.looks?'Making sure that each toolhead can reach its part of the print.':'Saving your toolhead choice in a copy of the file.'}</p><div class="bar"><i class="goes"></i></div></div>`;
  else if(q.pick>=0){
    const i=q.pick, now=q.map[i], w=q.want[i], moved=q.chosen!==now, o=moved?usedBy(q,q.chosen):-1, x=moved?null:[...p.stop,...p.warn].find(x=>x.head===now), lv=moved?Math.max(matchOf(q,i,q.chosen).level,o>=0?matchOf(q,o,now).level:0):matchOf(q,i,now).level;
    h=headline('Choose the Toolhead')+`<div class="infile">${patch(w.c,'big')}<div><p class="muted">In the file</p><b>${colourName(w.c)}</b><p>${esc(w.type)}${w.need>0?', '+Math.ceil(w.need)+' g':''}</p></div>${sign(lv)}<div class="says"><b>${esc(moved?`${colourName(w.c)} prints with T${q.chosen}${o>=0?`. ${colourName(q.want[o].c)} prints with T${now}`:''}`:x?x.title:unsure(q)?'The toolhead in the file is not known':fil?`T${now} matches the file`:'The filament is not known')}</b><p class="muted">${esc(moved?(o>=0?'The two toolheads swap.':''):x?x.text:'')}</p></div></div>
    <p class="muted" style="margin:14px 0 6px">${fixed(q)?'The slicer chose the toolheads. Change them in the slicer.':'On the printer'}</p><div class="seven">${v.heads.map((e,n)=>{ const why=never(q,i,n), mt=matchOf(q,i,n), by=usedBy(q,n); return `<button data-d="n${n}" class="tile" aria-pressed="${q.chosen===n}" ${why||fixed(q)&&n!==now?`aria-disabled="true" data-why="${esc(why?(why=='Disabled'?`Toolhead ${n} is disabled.`:why=='Too near the side'?'The print is too near the side for this change.':why+'.'):'The slicer chose the toolheads.')}"`:''}><b>T${n}</b><svg viewBox="0 0 64 60">${spool(e.c,e.state!=0&&e.state!=4)}</svg><span>${esc(e.type)}</span><span class="muted">${gramsOf(n)||'\u00a0'}</span>${why?`<span class="hot">${esc(why)}</span>`:`<span class="${mt.level==2?'bad':mt.level?'hot':'ok'}">${esc(mt.word)}</span>`}<span class="muted">${n===now?'Now':by>=0&&!why&&!fixed(q)?`Swap ${patch(q.want[by].c,'mini')}`:'\u00a0'}</span></button>` }).join('')}</div>
    <div class="two">${fixed(q)?'<span></span><button class="b" data-d="back">Close</button>':`<button class="b" data-d="${!moved&&x?'load':'back'}">${!moved&&x?'Open toolhead '+now:'Cancel'}</button><button class="b main" data-d="take" ${moved?'':'disabled'}>${o>=0?'Swap':'Choose'}</button>`}</div>`;
  }else if(q.step==1){
    const l=q.used, kinds=[...new Set(l.map(i=>q.want[i].type).filter(Boolean))].join(', '), facts=[['Print time',time?mins(time):'Not known','time'],time&&!v.live?[dayAhead(after(time))?'Ends '+dayAhead(after(time)):'Finishes at',clockOf(after(time)),'time']:0,['Filament',m.filament_weight_total?Math.round(m.filament_weight_total)+' g '+kinds:kinds||'Not known'],f.layers||m.layer_count?['Layers',f.layers||m.layer_count]:0,f.layer||m.layer_height?['Layer height',(f.layer||m.layer_height)+' mm']:0,m.object_height?['Height',Math.round(m.object_height)+' mm']:0].filter(Boolean);
    h=headline('File Details','Step 1 of 3')+`<div class="file"><div class="pi">${u?`<img src="${esc(u)}" alt="The part">`:ic('layers')}</div><div><p class="name long">${esc(name)}</p><dl class="fs">${facts.map(x=>`<div><dt>${x[0]}</dt><dd class="${x[2]||''}">${esc(x[1])}</dd></div>`).join('')}</dl><p class="muted">${!q.read?'Reading the file':l.length==1?'1 colour':l.length?l.length+' colours':'The file does not list its colours'}</p><div class="pal">${l.map(i=>`<div>${patch(q.want[i].c)}<span>${q.want[i].need>0?Math.ceil(q.want[i].need)+' g':colourName(q.want[i].c)}</span></div>`).join('')}</div></div></div><div class="two"><button class="b" data-d="del" ${v.live&&v.ps.filename===q.file?'disabled':''}>${ic('trash-2')}Delete</button><button class="b main" data-d="next" ${q.read?'':'disabled'}>Next</button></div>`;
  }else if(q.step==2){
    const frame=i=>mineOf(q)?q.map[i]!==q.base[i]:q.proposed&&q.map[i]!==i;
    h=headline(q.pair?(f.mode=='MIRROR_PRINT'?'Mirror Print':'Copy Print'):q.used.length==1?'Check the Filament':'Check the Filaments','Step 2 of 3')+`<p class="line ${tint}">${esc(say1)}</p><div class="pairs"><div class="ptop muted"><span>In the file</span><span></span><span>On the printer</span></div>${q.used.map(i=>{ const n=q.map[i], w=q.want[i], mt=matchOf(q,i,n), e=v.heads[n]; return `<div class="pair">${patch(w.c)}<div><b>${colourName(w.c)}</b><p class="muted">${esc(w.type)}${w.need>0?', '+Math.ceil(w.need)+' g':''}</p></div>${sign(mt.level)}<button class="to ${frame(i)?'framed':''}" data-d="i${i}"><svg viewBox="0 0 64 60">${spool(e.c,e.state!=0&&e.state!=4)}</svg><span><b>Toolhead ${n}</b><span class="muted">${esc(holds(n))}</span>${mt.level?`<span class="${mt.level==2?'bad':'hot'}">${mt.level==2?'Not '+esc(w.type):mt.word}</span>`:''}</span>${fixed(q)?'':ic('chevron-right')}</button></div>` }).join('')}</div><div class="two"><button class="b" data-d="${mineOf(q)?'undo':'back'}">${mineOf(q)?'Undo':'Back'}</button><button class="b main" data-d="next" ${can?'':'disabled'}>Next</button></div>`;
  }else{
    const wrong=q.used.filter(i=>matchOf(q,i,q.map[i]).level>0).length;
    h=headline('Confirm the Toolheads','Step 3 of 3')+`<p class="line ${!can||unsure(q)||!fil?tint:wrong?'hot':'muted'}">${esc(!can||unsure(q)||!fil?say1:wrong?(wrong==1?'1 toolhead to check':wrong+' toolheads to check'):q.used.length==1?'The toolhead matches the file':'All toolheads match the file')}</p><div class="last">${q.used.map(i=>{ const n=q.map[i], w=q.want[i], mt=matchOf(q,i,n), e=v.heads[n]; return `<div class="tile">${patch(w.c,'wide')}<span>${colourName(w.c)}</span>${ic('arrow-down')}<svg viewBox="0 0 64 60">${spool(e.c,e.state!=0&&e.state!=4)}</svg><b>T${n}</b><span class="${mt.level==2?'bad':mt.level?'hot':'ok'}">${esc(mt.word)}</span></div>` }).join('')}</div><p class="muted" style="margin-top:12px">Make sure the bed is clear.</p><div class="two"><button class="b" data-d="back">Back</button><button class="b main" data-d="print" ${can?'':'disabled'}>${ic('play')}Print</button></div>`;
  }
  if(h===shown) return; const at=document.activeElement&&document.activeElement.dataset?document.activeElement.dataset.d:'', y=dlg.scrollTop; shown=h; dlg.innerHTML=h; dlg.scrollTop=y; if(at){ const e=dlg.querySelector(`[data-d="${at}"]`); if(e) e.focus() }
}
// A direct file with a changed toolhead needs a copy first: the printer writes it, and the file itself does not change.
// For the other files Sovol's mapping changes the toolheads, and the printer only looks if they reach the print
async function beginPrint(q){
  const name=q.file, order=q.map.join(''), direct=!!q.f&&q.f.direct===true, part=direct?changesOf(q)>0:order!='0123456'&&reachKnown(); let start=name;
  const no=(why,asIs)=>{ if(setup===q) setup=null; shown=''; open(`${top('The print did not start')}<p class="muted" style="overflow-wrap:anywhere">${esc(why.replace(/\.?$/,'.'))}${asIs?'':' Try again, or choose the toolheads in the slicer.'}</p><div class="two"><span></span><button class="b main" data-d="close">OK</button></div>`) };
  try{
    q.making='yes'; q.looks=!direct;
    if(part){ stepsDraw(); const until=Date.now()+130000; let bad=''; const mineNow=()=>{ const f=s.file_heads||{}; return f.file===name&&f.map===order&&!!f.check===q.looks?f:null };
      await gcode(`FILE_HEADS FILE="${name}" MAP=${order}${q.looks?' CHECK=1':''}`); await pause(400);
      for(;;){ const f=mineNow(); if(f&&f.state=='failed'){ bad=String(f.why||'The printer gave no reason'); break } if(f&&f.state=='done'){ if(direct) start=f.path; break } if(Date.now()>until) return no('It took too long'); if(!online) return no('The connection to the printer was lost'); await pause(300) }
      if(bad) return no(bad,true); if(!start) return no('The printer did not make a copy of the file') }
    // The printer must have the toolheads before the print starts
    { const want=direct?'0123456':order, sv=vars(), x=[], on=/^(true|1)$/i.test(String(sv.continue_printing_nozzle_enabled)), from=q.map[q.f?q.f.main:0];
      if(String([].concat(sv.map_nozzles||'').join(''))!==want||!/^(true|1)$/i.test(String(sv.map_nozzles_enabled))) x.push(`SAVE_VARIABLE VARIABLE=map_nozzles VALUE='"${want}"'`,'SAVE_VARIABLE VARIABLE=map_nozzles_enabled VALUE=True');
      // Sovol's one-pair backup spool works only in a file for one toolhead
      if(on&&q.f&&!q.several&&+sv.continue_printing_nozzle_tgt!==from){ if(+sv.continue_printing_nozzle_src!==from) x.push('SAVE_VARIABLE VARIABLE=continue_printing_nozzle_src VALUE='+from) }else if(on) x.push('SAVE_VARIABLE VARIABLE=continue_printing_nozzle_enabled VALUE=False');
      if(x.length) await gcode(x.join('\n')) }
  }catch(e){ return no(reason(e)) }
  if(setup===q){ setup=null; close() } if(v.live||!online) return; go('status'); say('The print did not start',rpc('printer.print.start',{filename:start},0));
}
// ---------- why a print paused or stopped ----------
// The touchscreen's list, with the words for this page: [message, title, what it means, steps, a button: its words and its command].
// $1 is the first thing found in the message. A message that is not here shows as it is, without steps
const PAUSES = [
 [/Feeder (\d)'s filament is stuck/, "T$1 does not feed", "The filament does not move into the toolhead.",["Make sure that the T$1 spool turns freely.", "Look for a knot or a break in the filament.", "Click Resume. The print continues from this point."]],
 [/run out or snapped at feeder (\d)/, "T$1 has no more filament", "The filament has run out or is broken.",["Push new filament for T$1 into the AFS.", "Load T$1 with the button below.", "Click Resume. The print continues from this point."]],
 [/ran out on T(\d).*T\d can't take over/, "T$1 has no more filament", "The backup toolhead is not ready.",["Push new filament for T$1 into the AFS.", "Load T$1 with the button below.", "Click Resume. The print continues from this point."]],
 [/Head changes are locked/, "The toolheads are not in the right places", "An earlier change failed. The printer cannot change toolheads.",["Put each loose toolhead fully in its dock.", "Click \"Toolheads are in place\". The printer checks its sensors.", "Click Resume."], ["Toolheads are in place", "NOZZLE_CLEAR_FAULT"]],
 [/T(\d) can't be picked up: its dock is empty/, "T$1 is not in its dock", "The printer cannot fetch the toolhead.",["Find T$1 and put it fully in its dock.", "Click Resume. The printer tries again."]],
 [/T(\d) can't be put back: its dock is already full/, "The T$1 dock is full", "The printer cannot put the toolhead on the carriage into its dock.",["Make sure that each toolhead is in its own dock.", "Click Resume. The printer tries again."]],
 [/T(\d) can't be put back: no head/, "There is no toolhead on the carriage", "The printer was trying to dock T$1.",["Find T$1 and put it fully in its dock.", "Click Resume."]],
 [/the head lock didn't open(?: \(T(\d)\))?/, "The toolhead lock did not open", "All toolheads are in their docks.",["Look for filament or dirt in the lock on the carriage.", "Click Resume. The printer tries again."]],
 [/T(\d) should be on the carriage/, "T$1 is not on the carriage", "The printer looked for it there, but its dock is full.",["Make sure that the carriage is empty.", "Make sure that each toolhead is fully in its dock.", "Click Resume."]],
 [/can't tell which head is on the carriage/, "Which toolhead is on the carriage?", "The dock sensors do not give a clear answer.",["Make sure that each toolhead is fully in its dock.", "Look for dirt on the dock sensors.", "Click Resume."]],
 [/bumped into something/, "The toolhead hit something", "The printer then could not home again.",["Remove loose filament and parts from the bed.", "Make sure that the toolheads can move freely.", "Click Resume. The printer homes again."]],
 [/T(\d) ran out and T\d could not take over|T(\d) has run out and no backup/, "T$1 has no more filament", "The backup toolhead is not ready.",["Push new filament for T$1 into the AFS.", "Load T$1 with the button below.", "Click Resume. The print continues from this point."]],
 [/Can't resume: T(\d) (?:isn't ready|has no filament)/, "T$1 is not ready", "The print cannot continue without filament in T$1.",["Push filament for T$1 into the AFS.", "Load T$1 with the button below.", "Click Resume."]],
 [/no filament in T(0) \([^)]*\)(?!,)|T(0) is not loaded\. Load T0/, "T$1 is not loaded", "The filament is not at the nozzle.",["Load T$1 with the button below.", "Click Resume."]],
 [/no filament in (T\d(?: \([^)]*\))?(?:, T\d(?: \([^)]*\))?)*)/, "There is no filament in $1", "The print needs it.",["Push filament into the AFS for each empty toolhead.", "Click each empty toolhead under Filament and load it.", "Click Resume."]],
 [/T(\d)'s filament did not move during its purge/, "No filament comes from T$1", "The printer tried to push filament, but it did not move.",["Make sure that the spool turns freely.", "Look for a blocked nozzle.", "Click Resume."]],
 [/T(\d) is only at (?:\d+) C/, "T$1 is too cold", "The filament cannot melt at this temperature.",["Set the temperature of T$1 under Control.", "Wait until T$1 is hot.", "Click Resume."]],
 [/T0's height measurement can't be trusted/, "The height of T0 is not known", "The printer measured different heights.",["Clean the tip of T0 and the plate below it.", "Click Resume. If it occurs again, stop the print."]],
 [/Feeder (\d) couldn't be checked/, "The AFS is not responding for T$1", "Its motion sensor gave no value, so this check is not possible.",["Make sure that the T$1 spool turns freely.", "Look for a loose cable at the AFS.", "Click Resume."]],
 [/still being loaded/, "Filament is still loading", "The print cannot continue until it is loaded.",["Wait until loading finishes, or cancel it here.", "Click Resume."]],
 [/head change failed while loading/, "A toolhead change failed", "The printer cannot continue this print.",["Click Stop.", "Make sure that each toolhead is fully in its dock.", "Start the print again."]],
 [/[Ss]paghetti/, "The camera detected loose filament", "The print may have come off the bed.",["Look at the print.", "If it looks fine, click Resume.", "If it does not, click Stop."]],
 [/FILAMENT RUNOUT on T(\d)/, "T$1 has no more filament", "The print cannot continue without it.",["Push new filament for T$1 into the AFS.", "Load T$1 with the button below.", "Click Resume. The print continues from this point."]],
 [/FILAMENT RUNOUT|T0 is empty/, "T0 has no more filament", "The print cannot continue without it.",["Push new filament into the T0 hole at the left.", "Load T0 with the button below.", "Click Resume. The print continues from this point."]],
 [/too cold to move filament/, "The nozzle is too cold", "The filament cannot melt at this temperature.",["Set the temperature of the toolhead under Control.", "Wait until it is hot.", "Click Resume."]],
 [/Loading failed/, "The filament did not load", "It did not get to the nozzle.",["Cut the filament tip flat.", "Push it in again, then load it under Filament.", "Click Resume."]],
 [/(?:ran out on T(\d)|T(\d) has no filament)/, "T$1 has no more filament", "The print needs filament in T$1 to continue.",["Push new filament for T$1 into the AFS.", "Load T$1 with the button below.", "Click Resume. The print continues from this point."]],
 [/before the first layer: no filament moved in T(0)\./, "No filament comes from T$1", "The printer found this before the first layer.",["Load T$1 with the button below.", "Click Resume. The printer purges T$1 and checks again."]],
 [/[Nn]o filament moved in T(0)\./, "No filament comes from T$1", "The print is paused.",["Load T$1 with the button below.", "Click Resume. The print continues from this point."]],
 [/before the first layer: no filament moved in T(0(?:, T\d)+)/, "No filament comes from T$1", "The printer found this before the first layer.",["Load T0 with the button below.", "Look for a blocked nozzle in the other toolheads.", "Make sure that their spools turn freely.", "Click Resume. The printer checks again."]],
 [/before the first layer: no filament moved in T(\d(?:, T\d)*)/, "No filament comes from T$1", "The printer found this before the first layer.",["Make sure that the spool turns freely.", "Look for a blocked nozzle.", "Click Resume. The printer checks again."]],
 [/[Nn]o filament moved in T(\d(?:, T\d)*)/, "No filament comes from T$1", "The print is paused.",["Make sure that the spool turns freely.", "Look for a blocked nozzle.", "Click Resume. The printer checks again."]],
 [/T(\d) couldn't be picked up/, "The printer cannot fetch T$1", "The toolhead did not lock on the carriage.",["Make sure that T$1 is fully in its dock.", "Click Resume. The printer tries again."]],
 [/T(\d) couldn't be put back/, "The printer cannot dock T$1", "The toolhead did not go into its dock correctly.",["Look for filament or dirt in the T$1 dock.", "Click Resume. The printer tries again."]],
 [/More than one (?:head is out of its dock|dock is empty)/, "More than one toolhead is out of its dock", "Only one toolhead can be on the carriage.",["Put the loose toolheads back into their docks.", "Make sure that each toolhead is fully in its dock.", "Click Resume."]],
 [/T(\d)'s temperature reading is wrong/, "The T$1 temperature is wrong", "The printer does not use a toolhead with an incorrect temperature.",["Take T$1 out of its dock.", "Look for dirt or damage on its contacts.", "Put T$1 back. Then click Resume."]]
]
const TOO_HOT=["Switch the printer off. A heater could still be on.", "When it is cool, look for damage on the heater, the sensor and the wires.", "If there is no damage, switch the printer on. Watch the temperature.", "If this occurs again, switch the printer off and do not use it."];
const STOPS = [
 [/Move out of range/, "A move was out of range", "The file moves a toolhead outside the area that the printer can use.", ["Make sure that the slicer uses the M1D printer profile.", "Slice the model again."]],
 [/Extrude below minimum temp/, "The nozzle was too cold", "The printer does not push filament through a cold nozzle.", ["Make sure that the file sets a nozzle temperature.", "Slice the model again."]],
 [/M112|emergency stop|webhooks request/i, "The emergency stop was used", "", ["Make sure that the toolheads can move freely.", "Click Restart. Then click Home axes under Move."]],
 [/Heater (\S+) not heating at expected rate/, "$1 did not heat correctly", "", ["Let the printer cool down.", "Look at the heater and sensor wires.", "Click Restart. Then click Home axes under Move."]],
 [/ADC out of range/i, "A temperature was out of range", "The printer stopped. The cause could be a heater, a sensor or a wire.", TOO_HOT],
 [/(?:MCU|Heater) .*(?:sensor|thermistor)/i, "A temperature sensor is not working correctly", "", ["Look for a loose plug or a broken sensor wire.", "Click Restart. Then click Home axes under Move."]],
 [/(?:Communication timeout during homing|homing stopped, because a control board)/i, "Homing stopped", "A control board answered too late.", ["Start the print again.", "If this occurs again, switch the printer off and on."]],
 [/Lost communication/i, "A control board is not responding", "", ["Switch the printer off. Wait 10 seconds.", "Look for a loose cable.", "Switch the printer on."]],
 [/Timer too close/i, "A control board received a command too late", "", ["Click Restart. Then click Home axes under Move.", "If this occurs again, switch the printer off and on."]],
 [/^The printer restarted$/, "The printer restarted", "This print cannot continue.", ["Remove the print from the bed.", "Start the print again from Files."]],
 [/not connected|startup/i, "The printer software is not running", "", ["Wait one minute.", "If this page stays, click Restart."]]
]
const heaterName=n=>n=='heater_bed'?'The bed':n=='extruder'?'The T0 nozzle':/Nozzle_(\d)/.test(n)?'The T'+/Nozzle_(\d)/.exec(n)[1]+' nozzle':n;
// A temperature outside its limits: the message names the sensor, the value and the limits. The page does not say that the heaters are off, because it cannot know this
function outOfRange(t){
  const m=SENSOR.exec(t); if(!m) return null; const k=m[1], now=+m[2], low=+m[3], high=+m[4], n=/(?:^| )extruder$/.test(k)?0:/Nozzle_(\d)/.exec(k)?.[1];
  const one=n!=null?'Toolhead '+n:/heater_bed|^bed$/i.test(k)?'The bed':/chamber/i.test(k)?'The chamber':/mcu|board|host|_pi\b/i.test(k)?'The control board':'', limit=now>high?high:low;
  // A value just past its limit is rounded away from it, so that the two numbers are never equal
  let shown=Math.round(now); if(shown===Math.round(limit)) shown=now>high?Math.ceil(now*10-.001)/10:Math.floor(now*10+.001)/10;
  if(now>high) return {title:one?one+' was too hot':'A temperature was too high',what:`The sensor measured ${shown}°. The limit is ${Math.round(high)}°. The printer stopped.`,steps:TOO_HOT,act:null,known:true,unsafe:true};
  return {title:'Temperature sensor fault'+(one?': '+one.charAt(0).toLowerCase()+one.slice(1):''),what:`The sensor measured ${shown}°. The printer stopped.`,steps:["Switch the printer off.","Look for a loose plug or a broken sensor wire.","Switch the printer on. Then click Home axes under Move."],act:null,known:true,unsafe:true};
}
function explain(t,list){
  if(list===STOPS){ const e=outOfRange(String(t||'')); if(e) return e }
  t=String(t||'').trim(); const plainT=t.replace(/(T\d) \([^)]*\)/g,'$1'), low=x=>x.charAt(0).toLowerCase()+x.slice(1);
  for(const e of list){ const m=[t,low(t),plainT,low(plainT)].map(x=>e[0].exec(x)).find(Boolean); if(!m) continue;
    let one=(m[1]||m[2]||'').replace(/ \([^)]*\)/g,''); if(list===STOPS) one=heaterName(one); const put=x=>x.replace(/\$1/g,one).replace('for T0 into the AFS','into the T0 hole at the left');
    return {title:put(e[1]),what:put(e[2]),steps:e[3].map(put),act:e[4]||null,known:true,unsafe:e[3]===TOO_HOT} }
  const cut=/^(.{8,70}?)(?:[.!?:] +|\s*\n\s*)([\s\S]+)$/.exec(t); return {title:cut?cut[1]:t.length>70?'The printer reported a problem':t,what:cut?cut[2]:t.length>70?t:'',steps:[],act:null,known:false};
}
// ---------- during a print: a pause with a reason, and questions of the printer ----------
// An error that paused the print. The printer's message then says "Paused." and why. It stays until the print goes on,
// although loading filament puts other words there. The window opens by itself, once for each error
let trouble='', troubleShown='', wasDry=false, askShown='', asked=null;
function solving(msg){ const m=/T(\d) (?:has run out|ran out)\. T(\d) is taking over/.exec(msg)||/RUNOUT on T(\d): continue printing on T(\d)/.exec(msg); if(m) return `T${m[2]} takes over from T${m[1]}`; const f=/Feeder (\d)'s filament stopped moving\. Checking/.exec(msg); return f?`Looking for a blocked nozzle in T${f[1]}`:'' }
function troubleNow(){
  if(!v.held){ if(v.ready){ trouble=''; wasDry=false } return }
  const m=/^Paused\.\s+(.+)/.exec(v.msg)||/^Print (?=paused before )(.+)/.exec(v.msg)||/^Print (?:paused|waiting): (.+)/.exec(v.msg);
  if(m&&!solving(v.msg)&&!/paused for 30 minutes|already paused|detected while paused/.test(m[1])){ const t=m[1].charAt(0).toUpperCase()+m[1].slice(1); if(t!==trouble){ trouble=t; wasDry=false } }
  // The filament is in again: this is a usual pause now. The state must have been different first, because the message can come before the sensors show it
  const d=trouble&&/^T(\d) has no more filament/.exec(explain(trouble,PAUSES).title); if(d){ const st=v.heads[+d[1]].state; if([0,1,3].includes(st)) wasDry=true; else if(st==2&&wasDry&&!v.job&&!own.job){ trouble=''; troubleShown=''; if(dlg.open&&$('#trT')) close() } }
}
const byTouch=x=>PHONE.matches?x.replace(/\bClick\b/g,'Touch').replace(/\bclick\b/g,'touch'):x;
const stepList=l=>l.length?`<ol class="todo">${l.map(x=>`<li>${esc(byTouch(x))}</li>`).join('')}</ol>`:'';
function troubleWindow(){
  const t=trouble, e=explain(t,PAUSES), m=/\bT(\d)\b|(?:[Ff]eeder|[Hh]ead|Toolhead) (\d)\b/.exec(t), n=m?+(m[1]||m[2]):-1, fills=n>=0&&!e.act&&e.steps.some(x=>x.includes(`Load T${n} with the button below`));
  open(`${top('Print paused')}<p id="trT" class="name long bad">${esc(e.title)}</p>${e.what?`<p class="muted long">${esc(e.what)}</p>`:''}${stepList(e.steps)}<p class="why muted" id="trW"></p><div class="two three">${e.act?`<button class="b" data-d="act">${esc(e.act[0])}</button>`:n>=0?`<button class="b" data-d="fill" id="trF">${fills?'Load toolhead '+n:'Toolhead '+n}</button>`:''}<button class="b main" data-d="go" id="trG">${ic('play')}Resume</button><button class="b stop" data-d="stop">${ic('square')}Stop</button></div>`,
    {act(){ say('The printer did not do this',gcode(e.act[1])) },fill(){ if(!fills) return head(n); if(!v.free) return; if(n){ close(); filamentJob('load',n) }else if(v.guesses&&noz0()){ close(); filamentJob('load',0) }else pushIn() },go(){ close(); ACTS.resume() },stop(){ ACTS.stop() }});
  // Resume stays grey only while the printer is sure that there is no filament at the nozzle
  dlg.classList.add('wide');
  live=()=>{ if(!v.held||trouble!==t) return close(); const h=n>=0?v.heads[n]:null, dry=fills&&h.state!=2&&h.state!=4, no=v.lock||(h&&fills&&(h.state==0||h.state==3)?(n?`Push new filament for T${n} into the AFS first.`:'Push new filament into the T0 hole first.'):fills&&h.state==2?`T${n} is loaded.`:'');
    if(fills) lock($('#trF'),no); lock($('#trG'),v.lock||(dry?`Load toolhead ${n} first.`:'')); text('#trW',v.lock||(fills?no:'')); $('#trG').className='b '+(dry?'':'main'); if($('#trF')) $('#trF').className='b '+(dry?'main':'') }; live();
}
// The print or the printer stopped with a fault
function stoppedWindow(){
  const halt=v.p=='halt', t=String(halt?(s.webhooks||{}).state_message||'':v.last&&v.last.why||'').replace(/\s*(Once the underlying issue is corrected|Please correct the config)[\s\S]*$/,'').replace(/\s*Printer is (shutdown|halted)\s*$/,'').trim(), e=explain(t||'The printer gave no reason',STOPS);
  const steps=halt?e.steps:e.steps.map(x=>x.replace('Click Restart. Then click','Click')).map(x=>x.replace(/^Click Restart\.\s*/,'')).filter(Boolean);
  open(`${top(halt?'Printer stopped':'Print stopped')}<p class="name long bad">${esc(e.title)}</p><p class="muted long">${esc(halt&&!e.unsafe?'The heaters and motors are off.':e.what)}</p>${stepList(steps)}${e.known&&t?`<details><summary>Full message</summary><p class="muted long">${esc(t)}</p></details>`:''}<div class="two"><button class="b" data-d="msgs">Messages</button>${halt?`<button class="b ${e.unsafe?'':'main'}" data-d="go">Restart</button>`:againOf()?`<button class="b main" data-d="again">Print again</button>`:'<span></span>'}</div>`,
    {msgs(){ close(); msgs() },go(){ close(); say('The printer did not restart',rpc('printer.firmware_restart')) },again(){ askPrint(againOf()) }});
  live=()=>{ if(halt?v.p!='halt':v.live) close() };
}
// The two questions that hold a print: "Is the bed clear?" and a toolhead that is not in its dock. The touchscreen shows them too,
// and one answer closes both. The question of a test on the touchscreen (kind "step") is not for this page
function questionNow(){
  if(!v.ready) return null; const b=s.bed_check||{}, d=s.head_dock_check||{};
  if(+b.version>=2&&b.state=='asking'&&b.kind!='step') return {id:'bed'+b.question,of:'bed_check',q:b}; if(d.state=='asking') return {id:'dock'+d.question,of:'head_dock_check',q:d}; return null;
}
const askTitle=a=>a.of=='bed_check'?(a.q.kind=='remove'?'Clear the bed':a.q.kind=='again'?'Look again':'Is the bed clear?'):String(a.q.title||'The printer is waiting');
function questionWindow(){
  const a=asked; if(!a) return; let sent='', lost=false, drawn='';
  const answer=async(x)=>{ if(sent) return; sent=x; lost=false; if(live) live(); try{ const r=await post(`/printer/${a.of}/answer`,{answer:x,question:a.q.question}); if(r&&r.accepted===false) throw Error('no') }catch(e){ sent=''; lost=true } setTimeout(()=>{ if(sent===x&&asked&&asked.id===a.id){ sent=''; lost=true; if(live) live() } },12000); if(live) live() };
  const halt=x=>{ sure('Stop this print?','It cannot continue later. You can start it again from Files.','Stop print',()=>{ sent=''; answer(x) },()=>!!asked&&asked.id===a.id); redo=questionWindow };
  const acts={clear(){answer('clear')},object(){answer('object')},done(){answer('done')},halt(){halt(a.of=='bed_check'?'stop':'cancel')}}; (a.q.answers||[]).forEach((x,i)=>{ if(a.of!='bed_check') acts['a'+i]=()=>answer(x[0]) });
  open('',acts); dlg.classList.add('ask');
  live=()=>{ if(!asked||asked.id!==a.id) return close(); const q=asked.q; let h=top(esc(askTitle(asked)));
    if(a.of=='bed_check'){ const l=q.learning||{}, trains=l.mode!='ready', photo=q.photo&&typeof q.photo=='object'?q.photo.path:q.photo, src=photo?'/server/files/logs/'+String(photo).replace(/^\/?(server\/files\/logs\/)?/,'').split('/').map(encodeURIComponent).join('/'):'', seems=q.guess=='clear', rem=q.kind=='remove', again=q.kind=='again';
      h+=`<p class="${lost?'bad':'muted'} long">${lost?'Your answer did not reach the printer. Try again.':rem?'Remove the object. The print is waiting.':again?'The printer detected something here.':trains?'This is training object detection. Your answer allows the printer to build a model to improve accuracy.':'The print is waiting for your answer.'}</p>
      <div class="bedpic">${src?`<img src="${esc(src)}" alt="The bed">`:`<p>${q.error?esc(q.error):'No picture of the bed'}</p>`}${src?(q.spots||[]).map(p=>`<i style="left:${100*(p[0]-p[2])}%;top:${100*(p[1]-p[3])}%;width:${200*p[2]}%;height:${200*p[3]}%"></i>`).join(''):''}</div>
      <p class="guess">${sign(seems?0:1)}<span><b>${seems?'It looks clear':q.guess=='object'?'Something was detected':'Not sure'}</b> <span class="muted">The printer's guess</span></span>${trains?`<b class="time">Training ${l.answers||0} of ${l.needed||30}</b>`:''}</p>
      <div class="two">${rem?`<button class="b stop" data-d="halt" ${sent?'disabled':''}>Stop print</button><button class="b main" data-d="done" ${sent?'disabled':''}>${sent?'Looking':'Done'}</button>`:`<button class="b ${seems&&!again?'':'main'}" data-d="object" ${sent?'disabled':''}>Something is there</button><button class="b ${seems&&!again?'main':''}" data-d="clear" ${sent?'disabled':''}>${sent=='clear'?'Continuing':'Bed is clear'}</button>`}</div>`;
    }else{ const back=num(q.goes_on_in)&&q.goes_on_in>=0, l=(q.answers||[]).map((x,i)=>[...x,i]).filter(x=>x[0]!='cancel'), W={fixed:'Fixed',docked:'Docked',carriage:'On carriage',missing:'Missing',off:'Off'};
      h+=`<p class="${back?'ok':'hot'}" style="font-weight:600">${back?`The print continues in ${Math.round(q.goes_on_in)} s`:q.at_start?'The print start is waiting for you':'The print is waiting for you'}</p><div class="docks">${SAME.map(n=>{ const x=(q.heads||[])[n]; return `<div class="${x=='missing'?'gone':''}"><b>T${n}</b><span>${n?W[x]||'\u00a0':'Fixed'}</span></div>` }).join('')}</div><p class="long ${lost?'bad':''}">${lost?'Your answer did not reach the printer. Try again.':back?'You do not have to do anything.':esc(q.text)}</p>${q.heads_cooled?'<p class="hot long">The toolheads are cooler while the printer waits. They heat again after your answer.</p>':''}
      <div class="two three"><button class="b stop" data-d="halt" ${sent?'disabled':''}>Stop print</button>${l.map(x=>`<button class="b ${x[0]=='continue'?'main':''}" data-d="a${x[2]}" ${sent?'disabled':''}>${sent==x[0]?'Continuing':esc(x[1])}</button>`).join('')}</div>` }
    if(h!==drawn){ drawn=h; dlg.innerHTML=h } }; live();
}
// Opens the windows that a print needs, when no other window is open
function callPerson(){
  const a=questionNow(); if(asked&&(!a||a.id!==asked.id)&&dlg.open&&dlg.classList.contains('ask')) close(); asked=a; troubleNow(); if(!trouble) troubleShown='';
  if(document.hidden||!frame.hidden||dlg.open) return;
  if(a&&askShown!==a.id){ askShown=a.id; questionWindow() }else if(!a&&trouble&&troubleShown!==trouble){ troubleShown=trouble; troubleWindow() }
}
// ---------- Skip Objects ----------
// An object is its number (from the back left to the front right), its outline and its size. Names of the slicer can be random, so one shows only if it helps.
// The printer cannot take a skipped object back in this print
let skipSent=[], skipLate=false;
function skipList(){
  const e=s.exclude_object||{}, gone=e.excluded_objects||[], names={}, plainN=n=>String(n).replace(/_ID_\d+(_COPY_\d+)?$/i,'').replace(/\.(stl|3mf|step|stp|obj|amf)$/i,'').replace(/[_\s]+/g,' ').trim();
  const helps=n=>{ if(/^(object|part|body|mesh|model|shape|solid|component|assembly|group|untitled|unnamed|new|copy|file|download|export|default|merged|plate)?[\s\d().#-]*$/i.test(n)) return false; if(/[0-9a-f]{8}/i.test(n.replace(/[\s-]/g,''))&&/\d/.test(n)) return false; const l=n.replace(/[^A-Za-z\u00c0-\uffff]/g,'').length; return l>=3&&l>=n.replace(/\s/g,'').length/2&&(/[aeiouy\u00c0-\uffff]/i.test(n)||l<6) };
  const l=(e.objects||[]).map((o,i)=>{ const p=o.polygon||[], xs=p.map(a=>a[0]), ys=p.map(a=>a[1]), b=p.length?[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)]:null, t=plainN(o.name); names['_'+t]=1; return {name:o.name,title:helps(t)?t:'',p,b,at:o.center||(b?[(b[0]+b[2])/2,(b[1]+b[3])/2]:[0,0]),i,size:b?`${Math.max(1,Math.round(b[2]-b[0]))} × ${Math.max(1,Math.round(b[3]-b[1]))} mm`:'',gone:gone.includes(o.name),now:e.current_object===o.name} });
  if(Object.keys(names).length<2) l.forEach(o=>o.title='');
  l.sort((a,b)=>b.at[1]-a.at[1]||a.at[0]-b.at[0]||a.i-b.i); const rows=[]; l.forEach(o=>{ const r=rows[rows.length-1]; if(!r||r[0].at[1]-o.at[1]>25) rows.push([o]); else r.push(o) });
  return rows.flatMap(r=>r.sort((a,b)=>a.at[0]-b.at[0]||a.i-b.i)).map((o,n)=>({...o,number:n+1}));
}
function skipWhy(){ const k=s.skip_object||{}; return !v.live?'Available during a print.':v.starting?'You can skip objects once the print has started.':v.finishing?'The print is almost finished.':'' }
function skipWindow(){
  const k=s.skip_object||{}; if(skipWhy()) return;
  if(!k.labelled) return open(`${top('Skip is not available')}<p class="long">The slicer did not label the objects in this file.</p>${stepList(['In the slicer, open Process, then Advanced.','Under G-code output, select Label objects and Exclude objects.','Slice the plate again.'])}<p class="muted long">Then you can skip objects in the next print.</p><div class="two"><span></span><button class="b main" data-d="close">OK</button></div>`);
  if((k.left||0)+(k.skipped||0)<2) return open(`${top('Only one object')}<p class="long">This print has one object, so there is nothing to skip. Use Stop to end the print.</p><div class="two"><span></span><button class="b main" data-d="close">OK</button></div>`);
  let picked=[], note='', drawn='', sentAt=0; const acts={};
  const skip=()=>{ const l=skipList().filter(o=>picked.includes(o.name)&&!o.gone); if(!l.length) return; sure(l.length>1?`Skip ${l.length} objects?`:`Skip object ${l[0].number}?`,'You cannot undo this.','Skip',()=>{ skipSent=skipSent.concat(l.map(o=>o.name)); skipLate=false; picked=[]; sentAt=Date.now(); gcode(l.map(o=>`SKIP_OBJECT NAME="${o.name}"`).join('\n')).catch(e=>{ skipSent=[]; failed('The printer did not skip it')(e) }); show() },()=>v.live,'main'); redo=show };
  const show=()=>{ drawn=''; open('',acts); dlg.classList.add('steps3'); live=paint; paint() };
  const paint=()=>{ if(skipWhy()) return close(); const l=skipList(); skipSent=skipSent.filter(n=>l.some(o=>o.name===n&&!o.gone)); picked=picked.filter(n=>l.some(o=>o.name===n&&!o.gone)&&!skipSent.includes(n)); if(skipSent.length&&sentAt&&Date.now()-sentAt>180000){ skipSent=[]; skipLate=true }
    const how=o=>o.gone?3:skipSent.includes(o.name)?2:picked.includes(o.name)?1:0, free=l.filter(o=>how(o)<2).length, last=free-picked.length<=1;
    l.forEach((o,i)=>acts['o'+i]=()=>{ const w=how(o); note=''; if(w==3) note=`Object ${o.number} is already skipped`; else if(!w&&last) note='At least one object must remain. Use Stop to end the print'; else if(w<2) picked=w?picked.filter(n=>n!==o.name):[...picked,o.name]; paint() }); acts.skip=skip;
    const line=note||(skipLate?'The printer did not skip it. Try again':picked.length?picked.length+' selected':skipSent.length?(skipSent.length>1?`Skipping ${skipSent.length} objects`:'Skipping the object'):free<2?'The last object cannot be skipped. Use Stop to end the print':'Click an object to select it');
    const h=`${top('Skip Objects')}<p class="line ${note||skipLate?'hot':'muted'}">${line}</p><div class="skip"><svg viewBox="0 0 360 300" class="bed" role="img" aria-label="The bed from above">${[60,120,180,240,300].map(x=>`<path d="M${x} 0V300M0 ${x}H360" stroke="var(--line)" stroke-width=".7"/>`).join('')}${l.map((o,i)=>`<g data-d="o${i}" class="ob w${how(o)} ${o.now&&how(o)<2?'now':''}"><polygon points="${o.p.map(a=>`${a[0]},${300-a[1]}`).join(' ')}"/><circle cx="${o.at[0]}" cy="${300-o.at[1]}" r="11"/><text x="${o.at[0]}" y="${300-o.at[1]+5}">${o.number}</text></g>`).join('')}<text x="180" y="296" class="front">Front</text></svg><div class="obs">${l.map((o,i)=>{ const w=how(o); return `<button data-d="o${i}" class="t" aria-pressed="${w==1}" ${w>1?'style="opacity:.6"':''}><b class="no">${o.number}</b><span><b>${esc(o.title||o.size||'Object')}</b><small class="${w==2?'hot':o.now&&w<2?'ok':'muted'}">${w==3?'Skipped':w==2?'Skipping':o.now?'Printing now':o.title?o.size:'\u00a0'}</small></span>${w<2?`<i class="box">${w?ic('check'):''}</i>`:''}</button>` }).join('')}</div></div><div class="two"><button class="b" data-d="close">Close</button><button class="b main" data-d="skip" ${picked.length?'':'disabled'}>Skip selected</button></div>`;
    if(h!==drawn){ const y=dlg.querySelector('.obs'); const at=y?y.scrollTop:0; drawn=h; dlg.innerHTML=h; if(at) dlg.querySelector('.obs').scrollTop=at } };
  show();
}
// ---------- the other choices of a print ----------
const listed=o=>((o||{}).options||[]).filter(x=>x&&x.title&&Array.isArray(x.choices)&&x.command);
function settingsWindow(){
  let drawn='', layer=0, waits={}; const acts={skip(){ skipWindow() }}, A=()=>s.print_ahead||{}, first=()=>Math.max(2,(A().layer||0)+1), pick=()=>clamp(layer||first()+9,first(),Math.max(first(),A().layers||2));
  const put=(k,x,script)=>{ waits[k]={x,t:Date.now()}; gcode(script).then(later,e=>{ delete waits[k]; failed('The setting did not change')(e) }); if(live) live() }, is=(k,x)=>{ const w=waits[k]; if(w&&(String(w.x)===String(x)||Date.now()-w.t>8000)) delete waits[k]; return waits[k]?waits[k].x:x };
  const flow=d=>()=>{ const f=is('flow',Math.round((s.print_adjust||{}).flow||100)); put('flow',clamp(f+d,90,110),'M221 S'+clamp(f+d,90,110)) };
  Object.assign(acts,{fl:flow(-1),fm:flow(1),lless(){ layer=pick()-1; live() },lmore(){ layer=pick()+1; live() },lten(){ layer=pick()+10; live() },lset(){ const n=pick(); put('at',n,'LAYER_PAUSE LAYER='+n) },loff(){ put('at',0,'LAYER_PAUSE OFF=1') },back(){ const on=is('spool',(s.backup_match||{}).auto!==false); put('spool',!on,'BACKUP_SPOOL_AUTO ENABLE='+(on?0:1)) },
    bedlook(){ const m=((s.bed_check||{}).learning||{}).mode, on=is('bed',m!==undefined&&m!='off'); put('bed',!on,'FOREIGN_OBJECT_DETECTION ENABLE='+(on?0:1)) }});
  const row=(t,help,c)=>`<div class="set"><div><b>${t}</b>${help?`<p class="muted">${help}</p>`:''}</div>${c}</div>`, sw=(d,on,t)=>`<button class="plainb" data-d="${d}" role="switch" aria-checked="${on}" aria-label="${t}"><span class="sw"></span></button>`, st=(a,b,x,no)=>`<div class="stepper"><button class="b sq" data-d="${a}" ${no?'disabled':''} aria-label="Less">${ic('minus')}</button><b>${x}</b><button class="b sq" data-d="${b}" ${no?'disabled':''} aria-label="More">${ic('plus')}</button></div>`;
  open('',acts); dlg.classList.add('wide');
  live=()=>{ if(dlg.contains(document.activeElement)&&document.activeElement.tagName=='SELECT') return; const run=v.live&&!v.starting&&!v.finishing, a=A(), k=s.skip_object||{}, w=s.spaghetti_watch||{}, all=(k.left||0)+(k.skipped||0); let h='';
    if(k.fits===true){ const why=skipWhy(); h+=row('Skip Objects',why||(!k.labelled?'The slicer did not label the objects.':k.skipped?`${k.skipped} skipped of ${all}`:all==1?'1 object':all+' objects'),`<button class="b" data-d="skip" ${why?'disabled':''}>Open</button>`) }
    if(s.print_ahead){ const at=is('at',a.pause_at||0), ok=run&&a.state=='ready'&&first()<=(a.layers||0); h+=row('Pause at Layer',+at?`Will pause before layer ${at}`:ok?`Currently on layer ${a.layer||1} of ${a.layers}`:'Available during a print.',+at?`<button class="b" data-d="loff" ${v.ready?'':'disabled'}>Do not pause</button>`:`<div class="stepper">${`<button class="b sq" data-d="lless" ${ok?'':'disabled'} aria-label="Less">${ic('minus')}</button><b>${ok?pick():'–'}</b><button class="b sq" data-d="lmore" ${ok?'':'disabled'} aria-label="More">${ic('plus')}</button><button class="b" data-d="lset" ${ok?'':'disabled'}>Set</button>`}</div>`) }
    if(s.print_adjust&&num(s.print_adjust.flow)){ const f=is('flow',Math.round(s.print_adjust.flow)); h+=row('Flow',run&&v.runs?'Normal is 100%':'Available during a print.',st('fl','fm',f+'%',!(run&&v.runs))) }
    const lasting=[]; if((s.backup_match||{}).can_switch===true) lasting.push(row('Backup Spool','Continues with another toolhead that has the same make, type and colour.',sw('back',is('spool',s.backup_match.auto!==false),'Backup Spool')));
    if(+(s.bed_check||{}).version>=2){ const m=(s.bed_check.learning||{}).mode; lasting.push(row('Foreign Object Detection','The camera checks the bed before each print.',sw('bedlook',is('bed',m!==undefined&&m!='off'),'Foreign Object Detection'))) }
    const choose=(id,x,l)=>`<select data-c="${esc(id)}" aria-label="${esc(id)}">${l.map(o=>`<option value="${esc(o[0])}" ${String(o[0])===String(x)?'selected':''}>${esc(o[1])}</option>`).join('')}</select>`;
    if(w.available===true) lasting.push(row('Spaghetti Detection','The camera watches for loose filament during a print.',choose('watch',is('watch',w.mode),[['off','Off'],['record','Save pictures only'],['pause','Pause the print']])));
    listed(s.print_start).forEach(o=>lasting.push(row(esc(o.title),esc(o.help||''),choose('o:'+(o.id||o.title),is('o:'+(o.id||o.title),o.value),o.choices))));
    h=`${top('Print Settings')}${h?`<h3>This print</h3>${h}`:''}${lasting.length?`<h3>Every print</h3>${lasting.join('')}`:''}${h||lasting.length?'':'<p class="muted">The printer has no settings for this page.</p>'}`;
    if(h!==drawn){ const y=dlg.scrollTop; drawn=h; dlg.innerHTML=h; dlg.scrollTop=y; dlg.querySelectorAll('select[data-c]').forEach(e=>{ if(!v.ready) e.disabled=true; e.onchange=()=>{ const id=e.dataset.c, o=listed(s.print_start).find(o=>'o:'+(o.id||o.title)===id); e.blur(); put(id,e.value,id=='watch'?'SPAGHETTI_WATCH MODE='+e.value.toUpperCase():String(o.command).replace('{value}',e.value)) } }) } };
  live();
}
// ---------- pages ----------
// The address holds the page (#files), so a link can open it and a new version comes back to it
const VIEWS=['status',...['files','messages','versions'].filter(x=>!Array.isArray(window.M1D_TABS)||window.M1D_TABS.includes(x))], tabbed=x=>VIEWS.includes(x);
const PHONE=matchMedia('(max-width:560px)'), known=x=>VIEWS.includes(x)||x=='control'&&PHONE.matches;
let view=known(location.hash.slice(1))?location.hash.slice(1):'status', list=null, listWhy='', metas={}, kind='prints', inRows=false, listAt=0;
function go(to){ if(!known(to)) to='status'; const same=to==view; view=to; if(location.hash.slice(1)!=(to=='status'?'':to)) history.replaceState(null,'',to=='status'?location.pathname:'#'+to); if(!frame.hidden) mainsail(false); if(to=='status'||to=='control'){ $('#page').innerHTML='' } else if(!same||!$('#page').firstChild) PAGES[to](); show(); draw() }
// Control is a page of its own on a phone only. A wide window shows its parts on Status
PHONE.addEventListener('change',()=>{ if(!known(view)) go('status'); draw() });
function show(){ const st=view=='status'||view=='control'; document.body.dataset.view=view; $('main').hidden=!st||!frame.hidden; $('#page').hidden=st||!frame.hidden; $$('#nav button').forEach(b=>frame.hidden&&b.dataset.v==view?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current')); camera() }
addEventListener('hashchange',()=>go(location.hash.slice(1)||'status'));
const files=()=>tabbed('files')?go('files'):filesWindow();
// Calibrations and tests have their own list, with the touchscreen's rule: the file name decides
const kindOfFile=f=>{ const n=stem(f).replace(/^Sovol M1D_/i,''); return /^m1d-(flow|k)-test/.test(n)?'own':/^(first[-_ ]layer|flow[-_ ]?rate|flow[-_ ](test|calibration)|yolo(?![a-z])|pa[-_ ](test|line|pattern|tower)|pressure[-_ ]advance|k[-_ ](factor|line|test)(?![a-z])|temp(erature)?[-_ ]tower|retraction[-_ ](test|tower)|max[-_ ]?(flow|volumetric)|vfa(?=_|[- ](test|tower|speed)|$)|input[-_ ]shaping|tolerance[-_ ]test|blend-lift|purge-ways|m1d-7-head)/i.test(n)?'other':'prints' };
async function readFiles(){ const me=++listAt; try{ const l=(await rpc('server.files.list',{root:'gcodes'})).filter(f=>!/(^|\/)\./.test(f.path)&&!/^(m1d-changed|sda1)\//.test(f.path)).sort((a,b)=>b.modified-a.modified); if(me!=listAt) return; list=l; listWhy='' }catch(e){ if(me!=listAt) return; listWhy=reason(e) } if(view=='files') filesDraw() }
function filesPage(){
  $('#page').innerHTML=`<div class="ph"><div class="tabs" id="fK" role="tablist"><button role="tab" data-k="prints">Prints</button><button role="tab" data-k="other">Other</button><button role="tab" data-k="history">History</button></div><p class="muted" id="fW"></p><input id="fS" type="search" placeholder="Search" aria-label="Search the files" autocomplete="off"><select id="fO" aria-label="Order"><option value="new">Newest first</option><option value="name">By name</option></select><button class="b sq" data-r="0" aria-label="Pictures" title="Pictures">${ic('grid')}</button><button class="b sq" data-r="1" aria-label="List" title="List">${ic('rows')}</button></div><div id="fL"></div>`;
  $('#fS').value=find; $('#fS').oninput=e=>{ find=e.target.value; filesDraw() }; $('#fO').value=order; $('#fO').onchange=e=>{ order=e.target.value; e.target.blur(); filesDraw() };
  filesDraw(); readFiles(); rpc('server.database.get_item',{namespace:'m1d_screen',key:'files_in_rows'}).then(r=>{ if(!!r.value!=inRows){ inRows=!!r.value; if(view=='files') filesDraw() } }).catch(()=>{});
}
const low=(f,m)=>`<span class="time">${mins2(m&&m.estimated_time||nameTime(f.path))}</span><span>${m&&m.filament_weight_total?Math.round(m.filament_weight_total)+' g':''}</span><span class="muted">${when(f.modified)}</span>`, mins2=x=>x?mins(x):'';
// The last prints: how each one ended, and why. The reason is only in the notes of the touchscreen
let find='', order='new', past=null, whysOf=[], pastAt=0;
async function readPast(){ pastAt=Date.now(); try{ const [h,w]=await Promise.all([rpc('server.history.list',{limit:60,order:'desc'}),rpc('server.database.get_item',{namespace:'m1d_screen'}).then(r=>(r.value||{}).whys).catch(()=>[])]); past=(h.jobs||[]).filter(j=>j.status!='in_progress'); whysOf=Array.isArray(w)?w:[] }catch(e){ past=past||[] } if(view=='files'&&kind=='history') filesDraw() }
const metres=mm=>mm>=1000?(mm/1000).toFixed(mm<1e5?1:0)+' m':Math.round(mm)+' mm';
function totals(l){
  l=l.filter(j=>kindOfFile(ownFile(j.filename))=='prints'); if(!l.length) return ''; const good=l.filter(j=>j.status=='completed'), sum=(x,k)=>x.reduce((a,j)=>a+Math.max(0,+j[k]||0),0), off=l.filter(j=>j.status=='cancelled').length, bad=l.length-good.length-off;
  const tile=(n,b,s)=>`<div><span class="muted">${n}</span><b>${b}</b><span class="muted">${s}</span></div>`;
  return `<div class="tot">${tile('Completed',`${good.length} of ${l.length}`,[off?off+' cancelled':'',bad?bad+' failed':''].filter(Boolean).join(', ')||'All of them')}${tile('Print Time',mins(sum(l,'total_duration')),'In these prints')}${tile('Filament',metres(sum(l,'filament_used')),'In these prints')}${tile('Average Print',good.length?mins(sum(good,'total_duration')/good.length):'-',good.length?metres(sum(good,'filament_used')/good.length):'')}</div>`;
}
function pastDraw(box){
  if(!past||Date.now()-pastAt>60000) readPast(); const l=past||[]; box.className=l.length?'rows':'';
  box.innerHTML=l.length?totals(l)+l.map(j=>{ const f=ownFile(j.filename), gone=j.exists===false&&f===j.filename, how=j.status=='completed'?'Complete':j.status=='cancelled'?'Cancelled':'Error', w=how=='Error'?whysOf.find(x=>x&&x.file===j.filename&&Math.abs(x.at-(j.end_time||0))<120):null, u=j.exists===false?'':picture(j.filename,j.metadata||{});
    return `<button class="card" ${gone?`aria-disabled="true" title="This file is no longer on the printer."`:`data-f="${esc(f)}" title="${esc(stem(f))}"`}><div class="pi">${u?`<img src="${esc(u)}" alt="" loading="lazy">`:ic('layers')}</div><div><div class="name">${esc(nameOf(f))}</div><div class="${how=='Complete'?'ok':how=='Error'?'bad':'muted'}">${how}${w?': '+esc(explain(w.cause,STOPS).title):''}</div></div><div class="low"><span class="time">${mins(j.total_duration||0)}</span><span></span><span class="muted">${when(j.end_time||j.start_time)}</span></div></button>` }).join(''):`<p class="muted">${past?'No prints yet.':'Reading the last prints'}</p>`;
}
let watch=null, busyMeta=0, queue=[];
function filesDraw(){
  const box=$('#fL'); if(!box) return; const hist=kind=='history', l=(list||[]).filter(f=>kindOfFile(f.path)==kind&&nameOf(f.path).toLowerCase().includes(find.trim().toLowerCase())); if(order=='name') l.sort((a,b)=>nameOf(a.path).localeCompare(nameOf(b.path)));
  $$('#fK button').forEach(b=>b.setAttribute('aria-selected',b.dataset.k==kind)); $$('.ph [data-r]').forEach(b=>b.setAttribute('aria-pressed',(b.dataset.r=='1')==inRows));
  $$('.ph [data-r]').forEach(b=>b.hidden=hist); $('#fO').hidden=$('#fS').hidden=hist; if(hist){ if(watch) watch.disconnect(); queue=[]; marks(); return pastDraw(box) }
  box.className=inRows?'rows':'grid'; if(!l.length) box.className='';
  box.innerHTML=l.length?l.map(f=>`<button class="card" data-f="${esc(f.path)}" title="${esc(stem(f.path))}"><div class="pi">${ic('layers')}</div><div class="nm"><span class="name">${esc(nameOf(f.path))}</span><span class="cs"></span></div><div class="low">${low(f)}</div></button>`).join(''):`<p class="muted">${esc(listWhy||(list&&find.trim()?'No file has this name.':list?kind=='prints'?'No prints on the printer.':'No other files on the printer.':'Reading the files'))}</p>`;
  // Pictures and grams come only for the cards that a person sees
  if(watch) watch.disconnect(); queue=[]; watch=new IntersectionObserver(es=>{ es.forEach(e=>{ if(e.isIntersecting){ watch.unobserve(e.target); queue.push(e.target) } }); feed() },{root:$('#page'),rootMargin:'300px'}); box.querySelectorAll('.card').forEach(e=>watch.observe(e)); marks();
}
// The colours that a file uses, on its card. The card can be a new one, because the list can change during the read
function dots(p){ const c=(metas[p]||{}).cs; if(c) $$('#fL .card').forEach(e=>{ const x=e.dataset.f===p&&e.querySelector('.cs'); if(x) x.innerHTML=c.map(k=>`<i style="background:${esc(k)}"></i>`).join('') }) }
function feed(){ while(busyMeta<4&&queue.length){ const e=queue.shift(), p=e.dataset.f, f=(list||[]).find(x=>x.path===p); if(!f||!e.isConnected) continue; const put=m=>{ if(!e.isConnected) return; const u=picture(p,m); if(u){ const i=new Image; i.alt=''; i.onload=()=>e.querySelector('.pi').replaceChildren(i); i.src=u } e.querySelector('.low').innerHTML=low(f,m) };
  if(metas[p]&&metas[p].at===f.modified){ put(metas[p].m); dots(p); continue } busyMeta++; rpc('server.files.metadata',{filename:p}).then(m=>{ metas[p]={at:f.modified,m}; put(m); return readNeeds(p,m).then(n=>{ metas[p].cs=n?[...new Set(n.grams.map((g,i)=>g>0?n.colours[i]:'').filter(Boolean))]:[]; dots(p) }) }).catch(()=>{}).then(()=>{ busyMeta--; feed() }) } }
function marks(){ const now=v&&v.live&&kind!='history'?ownFile(v.ps.filename):''; $$('#fL .card').forEach(e=>e.classList.toggle('now',!!now&&e.dataset.f===now)); if($('#fW')) text('#fW',!v||kind=='history'?'':v.live?'The highlighted file is printing now':v.lock) }
function helped(m,fresh){ let e=explain(m.text,PAUSES); if(!e.known) e=explain(m.text,STOPS); if(!e.known) return `<p class="${fresh?'bad':''}" style="overflow-wrap:anywhere">${esc(short(m.text))}</p>`;
  return `<p class="${fresh?'bad':''}" style="font-weight:600">${esc(e.title)}</p>${e.what?`<p>${esc(e.what)}</p>`:''}${stepList(e.steps.filter(x=>!/button below|^Click Resume/.test(x)))}` }
function msgsPage(){ delete last['#mL']; $('#page').innerHTML='<div class="wrap p" id="mL"></div>'; msgsDraw(true) }
function msgsDraw(fresh){
  const box=$('#mL'); if(!box||view!='messages') return; const l=errors.slice().reverse(), halt=v&&v.p=='halt'?String((s.webhooks||{}).state_message||'').trim():'', now=Date.now()/1000;
  if(fresh) box.dataset.to=seenTo; const to=+box.dataset.to;
  html('#mL',(dueJobs.length?`<div class="msg" style="padding-bottom:14px"><p style="font-weight:600" class="hot">Maintenance due</p><p>${esc(dueJobs.filter(Boolean).join(', '))}</p><p class="muted">See the steps on the touchscreen: Settings, Maintenance.</p></div>`:'')+(halt?`<p class="bad" style="font-weight:600">The printer has stopped</p><p class="muted" style="white-space:pre-line;overflow-wrap:anywhere;margin-bottom:12px">${esc(halt)}</p>`:'')+(l.length?l.map(m=>`<div class="msg">${helped(m,m.time>to)}<p class="muted">${new Date(m.time*1000).toLocaleString('en-GB',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})}</p></div>`).join(''):halt?'':'<p class="muted">No messages.</p>'));
  // Read here is read on the touchscreen too
  if(v&&v.news&&!document.hidden){ seenTo=now; v.news=0; rpc('server.database.post_item',{namespace:'m1d_screen',key:'messages_seen',value:now}).catch(()=>{}) }
}
const msgs=()=>tabbed('messages')?go('messages'):msgsWindow();
// Without their tabs: the windows of version 10
let filesOpen=null;
async function filesWindow(){
  open(`${top('Files')}<p class="muted" id="fW">Reading the files</p><div id="fL"></div>`); let l;
  try{ l=(await rpc('server.files.list',{root:'gcodes'})).filter(f=>!/(^|\/)\./.test(f.path)&&!/^(m1d-changed|sda1)\//.test(f.path)).sort((a,b)=>b.modified-a.modified) }catch(e){ if($('#fW')) text('#fW',reason(e)); return }
  if(!$('#fL')) return; filesOpen=()=>{ if($('#fL')) filesWindow() };
  $('#fL').innerHTML=l.slice(0,60).map((f,i)=>`<button class="t f" data-d="f${i}" title="${esc(stem(f.path))}">${ic('layers')}<span>${esc(nameOf(f.path))}</span><b class="time">${nameTime(f.path)?mins(nameTime(f.path)):''}</b><b class="muted">${when(f.modified)}</b></button>`).join('');
  live=()=>{ if(!$('#fL')) return; const no=v.live?'You cannot start a file during a print.':v.job||own.job?'Wait for the filament. Then you can start a file.':!v.free?'Wait for the printer. Then you can start a file.':''; text('#fW',l.length?no:'No files on the printer.'); $('#fW').hidden=!$('#fW').textContent; $('#fL').querySelectorAll('button').forEach(b=>b.disabled=!!no) }; live();
  l.slice(0,60).forEach((f,i)=>dlg.acts['f'+i]=()=>askPrint(f.path,filesWindow));
}
function msgsWindow(){
  const l=errors.slice().reverse(), halt=v.p=='halt'?String((s.webhooks||{}).state_message||'').trim():'', now=Date.now()/1000;
  open(top('Messages')+(halt?`<p class="bad" style="font-weight:600">The printer has stopped</p><p class="muted" style="white-space:pre-line;overflow-wrap:anywhere">${esc(halt)}</p>`:'')+(l.length?l.map(m=>`<div class="msg">${helped(m,m.time>seenTo)}<p class="muted">${new Date(m.time*1000).toLocaleString('en-GB',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})}</p></div>`).join(''):halt?'':'<p class="muted">No messages.</p>')+`<p class="muted" style="margin-top:14px;font-size:14px">Device page ${esc(BUILD)}</p>`);
  // Read here is read on the touchscreen too
  if(v.news){ seenTo=now; rpc('server.database.post_item',{namespace:'m1d_screen',key:'messages_seen',value:now}).catch(()=>{}); draw() }
}
// Versions: only what the printer itself says. Nothing here starts an update
let vers=null;
function versPage(){
  $('#page').innerHTML='<div class="wrap p" id="vL"><p class="muted">Reading the versions</p></div>'; versRead();
}
// An update can come while this page is open, so it reads again each half minute
setInterval(()=>{ if(view=='versions'&&online&&!document.hidden) versRead() },30000);
async function versRead(){
  const no=()=>null, [k,m,mod,o]=await Promise.all([rpc('printer.info').catch(no),rpc('server.info').catch(no),fetch('/server/m1d_update/status').then(r=>r.ok?r.json():null).then(r=>r&&r.result).catch(no),rpc('printer.objects.list').catch(no)]);
  const names=((o||{}).objects||[]).filter(x=>x=='mcu'||x.startsWith('mcu ')), st=names.length?await rpc('printer.objects.query',{objects:Object.fromEntries(names.map(x=>[x,['mcu_version']]))}).catch(no):null;
  vers={k,m,mod,boards:names.map(x=>[x=='mcu'?'Main board':x.slice(4).replace(/_/g,' '),((st||{}).status||{})[x]?.mcu_version||'']).filter(x=>x[1])}; if($('#vL')&&view=='versions') versDraw();
}
const cleanV=x=>String(x||'').replace(/-g[0-9a-f]{6,}/,'').replace(/-dirty.*$/,'')||'Not known';
let boardsOpen=false;
function versDraw(){
  const {k,m,mod,boards}=vers, row=(i,t,line,n,more='')=>`<div class="ver">${ic(i)}<div><b>${t}</b>${line?`<p class="muted">${line}</p>`:''}${more}</div><div class="vn">${n}</div></div>`;
  let l='';
  // Only a version that GitHub gave and that is not higher than the installed one is "the newest"
  const nums=x=>String(x||'').split('.').map(Number), higher=(a,b)=>{ a=nums(a); b=nums(b); for(let i=0;i<3;i++) if((a[i]||0)!=(b[i]||0)) return (a[i]||0)>(b[i]||0); return false };
  if(mod) l+=row('layers','M1D Unleashed',mod.byHand?'Installed by hand. Install it one time from a computer to update it on the touchscreen.':mod.fresh?`Version ${esc(mod.newest)} is ready. Start it on the touchscreen: Settings, System.`:mod.problem?esc(mod.problem):mod.run&&mod.run.state=='working'?'The update is in progress.':mod.none?'No version has been published yet.':!mod.newest?'Not checked yet.':higher(mod.newest,mod.installed)?`Version ${esc(mod.newest)} is available. The touchscreen shows more: Settings, System.`:'This is the newest version.',mod.byHand?'':esc(mod.installed),mod.fresh&&(mod.changes||[]).length?`<ul style="margin:6px 0 0;padding-left:20px">${mod.changes.slice(0,6).map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'');
  const fw=mod&&(mod.firmware||{}).now; if(fw) l+=row('nozzle','Sovol firmware',(mod.firmware.fits||{})[fw]?'M1D Unleashed supports this firmware.':'M1D Unleashed does not support this firmware yet.',esc('V'+String(fw).replace(/^V/i,'')));
  l+=row('external-link','Device page','This page updates itself.',esc(BUILD)); if(k) l+=row('gauge','Klipper','Moves and heats the printer',esc(cleanV(k.software_version))); if(m) l+=row('hard-drive','Moonraker','Connects this page to the printer',esc(cleanV(m.moonraker_version)));
  if(!matchMedia('(display-mode: standalone)').matches&&!navigator.standalone) l+=row('phone','On your phone',PHONE.matches?'Put this page on your home screen. iPhone: touch Share, then Add to Home Screen. Android: open the menu of the browser, then touch Add to Home screen.':`Open <b>${esc(location.host+location.pathname)}</b> in the browser of your phone. The phone must be on the same network as the printer.`,'');
  if(boards.length) l+=row('cpu','Boards','',boards.length,`<details ${boardsOpen?'open':''}><summary class="muted">Version of each board</summary>${boards.map(b=>`<p><span>${esc(b[0][0].toUpperCase()+b[0].slice(1))}</span><span>${esc(cleanV(b[1]))}</span></p>`).join('')}</details>`);
  $('#vL').innerHTML=l; const d=$('#vL details'); if(d) d.ontoggle=()=>{ boardsOpen=d.open };
}
const PAGES={files:filesPage,messages:msgsPage,versions:versPage};
dlg.addEventListener('cancel',e=>{ e.preventDefault(); redo?redo():close() });
dlg.addEventListener('click',e=>{ if(e.target==dlg) return redo?redo():close(); const b=e.target.closest('[data-d]'); if(!b) return; if(b.dataset.d=='close') return redo?redo():close(); const f=dlg.acts[b.dataset.d]; if(f) f(); draw() });

// ---------- buttons ----------
const wish=(k,method,what)=>{ own[k]=Date.now(); draw(); rpc(method,{},0).then(later,e=>{own[k]=0;failed(what)(e)}) };
// On a phone Pause and Resume ask first, because a touch in a pocket or by accident must not change a print
const asks=(t,why,yes,f,can)=>PHONE.matches?sure(t,why,yes,f,can,'main'):f();
const ACTS={pause(){asks('Pause this print?','You can continue it later.','Pause',()=>wish('pausing','printer.print.pause','The print did not pause'),()=>v.p=='print')},resume(){asks('Resume this print?','Make sure that nothing is in the way of the toolheads.','Resume',()=>wish('resuming','printer.print.resume','The print did not continue'),()=>v.held)},
  stop(){sure('Stop this print?',(v.starting?'The printer will finish its start steps first. ':'')+'It cannot continue later. You can start it again from Files.','Stop print',()=>wish('stopping','printer.print.cancel','The print did not stop'),()=>v.live)},
  cancel(){ post('/printer/filament_steps/stop').then(later,failed('The job did not stop')) },files,again(){ const f=againOf(); if(f) askPrint(f) },answer(){ asked=questionNow(); questionWindow() },why(){ v.p=='halt'||!v.live&&v.last&&v.last.how=='error'?stoppedWindow():v.held&&trouble?troubleWindow():msgs() }};
$('#acts').onclick=e=>{const b=e.target.closest('[data-a]');if(b&&!b.disabled){ACTS[b.dataset.a]();draw()}};
$('#more').onclick=e=>{const b=e.target.closest('[data-f]');if(b&&!b.disabled)askPrint(ownFile(b.dataset.f))};
$('#opts').onclick=()=>settingsWindow();
$$('#nav button').forEach(b=>b.hidden=b.dataset.v!='control'&&!tabbed(b.dataset.v)); $('#nav').hidden=VIEWS.length<2; $('#noNav').hidden=VIEWS.length>1; $('#files2').hidden=tabbed('files'); $('#bell2').hidden=tabbed('messages'); $('#files2').onclick=files; $('#bell2').onclick=msgs;
$('#nav').onclick=e=>{const b=e.target.closest('[data-v]');if(b) go(b.dataset.v)};
$('#page').onclick=e=>{ const k=e.target.closest('[data-k]'), r=e.target.closest('[data-r]'), f=e.target.closest('[data-f]'); if(k){ kind=k.dataset.k; filesDraw() } else if(r){ inRows=r.dataset.r=='1'; rpc('server.database.post_item',{namespace:'m1d_screen',key:'files_in_rows',value:inRows}).catch(()=>{}); filesDraw() } else if(f) askPrint(f.dataset.f) };
$('#heads').onclick=e=>{const b=e.target.closest('.h');if(b){filRead();head(+b.dataset.n)}};
$('#bed').onclick=()=>temp('Bed',()=>v.bed,t=>say('The temperature did not change',gcode('M140 S'+t)),100,[55,60,80]);
// Only an M1D with the chamber heater has this line. 60 is the limit that the printer's own command allows
$('#box').onclick=()=>temp('Chamber',()=>v.box||[null,0],t=>say('The temperature did not change',gcode('SET_HEATER_TEMPERATURE HEATER=chamber_temp TARGET='+t)),60,[40,50,60]);
$('#noz').onclick=()=>headTemp(Math.max(0,v.sel));
$('#light').onclick=()=>{ const on=!v.light, slow=()=>gcode(`SET_PIN PIN=main_led VALUE=${on?1:0}`); own.light={on,t:Date.now()}; draw(); say('The light did not change',(s.quick_light||{}).available?post('/printer/quick_light/set',{on}).catch(slow):slow()) };
$('#cool').onclick=()=>say('The heat is still on',gcode('TURN_OFF_HEATERS'));
for(const [id,f] of [['speed',x=>'M220 S'+x],['fan',x=>'M106 S'+Math.round(x*2.55)]]){ const e=$('#'+id); e.oninput=()=>{dragging=id;label(id,+e.value)}; e.onchange=()=>{dragging='';own[id]={v:+e.value,t:Date.now()};say(id=='speed'?'The speed did not change':'The fan did not change',gcode(f(+e.value)));setTimeout(later,4100)} }
const fine=d=>say('The height did not change',gcode(s.print_adjust?`NOZZLE_HEIGHT ADJUST=${d}`:`SET_GCODE_OFFSET Z_ADJUST=${d} MOVE=1`)); $('#zd').onclick=()=>fine(-.02); $('#zu').onclick=()=>fine(.02);
$('#tA').onclick=()=>{tab.at='adj';draw()}; $('#tM').onclick=()=>{tab.at='mov';draw()};
$('#sizes').onclick=e=>{if(e.target.dataset.n){size=+e.target.dataset.n;draw()}};
$('#home').onclick=$('#homeB').onclick=()=>{ own.homing=true; draw(); gcode('G28').catch(failed('The printer did not home')).then(()=>{own.homing=false;later()}) };
$('#pad').onclick=e=>{const b=e.target.closest('[data-m]');if(b&&!b.disabled){const [i,d]=b.dataset.m.split(',').map(Number);move(i,d)}};
// The slicer's window has no real full screen, so the picture fills the whole page
const wide=on=>{ $('#cam').classList.toggle('wide',on); $('#full').setAttribute('aria-label',on?'Back to the page':'Full screen'); $('#full').innerHTML=ic(on?'x':'maximize') };
$('#full').onclick=()=>wide(!$('#cam').classList.contains('wide'));
addEventListener('keydown',e=>{ if(e.key=='Escape'&&!dlg.open) wide(false) });
// The picture is 16:9. SovolSlicer's web view made its box higher than that, with black bars
new ResizeObserver(()=>{ const c=$('#cam'); if(!c.classList.contains('wide')&&c.clientWidth) c.style.setProperty('--high',Math.ceil(c.clientWidth*9/16)+'px') }).observe($('#cam'));
new ResizeObserver(e=>{ const j=$('#job'); j.classList.toggle('tall',j.clientHeight>=230&&j.clientWidth>=680); const roomy=j.clientHeight>=330; j.classList.toggle('roomy',roomy); $('#more').hidden=!roomy }).observe($('#job'));
// Mainsail opens inside this page, because the slicer has no button to go back
const frame=$('#mainsail'); const mainsail=on=>{ if(on&&!frame.src) frame.src='/'; frame.hidden=!on; html('#toMain',on?ic('arrow-left')+'Device page':'<svg class="logo" aria-hidden="true"><use href="#i-mainsail"/></svg>Mainsail'); show() }; $('#toMain').onclick=()=>mainsail(frame.hidden);
$('#pict').onload=()=>{ $('#pict').hidden=false; camFail=0; note() }; $('#pict').onerror=()=>{ $('#pict').hidden=true; note(); if($('#pict').getAttribute('src')){ camFail++; setTimeout(camera,Math.min(3000*camFail,30000)) } };
document.addEventListener('visibilitychange',()=>{ camera(); if(!document.hidden) filRead() });
self.modeShown=()=>{for(const k in last)if(/\.(sp|path)$/.test(k))delete last[k];if(v)draw()};
draw(); if(PAGES[view]) PAGES[view](); show(); connect(); filConnect();
setInterval(()=>{ if(!document.hidden) draw() },1000); setInterval(()=>{ if(!document.hidden) filRead() },15000);
}
