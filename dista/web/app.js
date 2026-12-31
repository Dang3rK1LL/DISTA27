// UI state is local to this tab. The Python engine supplies the event times.
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clean = s => String(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
const number = n => n.toLocaleString('en-GB');
const pad = n => String(n).padStart(2,'0');
function time(s, precise=false) {
  s=Math.floor(s);
  return pad(Math.floor(s/3600))+':'+pad(Math.floor(s/60)%60)+(precise?':'+pad(s%60):'');
}
function mins(s,sign=false) {
  const x = Math.abs(s);
  return (s<0?'−':s>0 && sign?'+':'')+(x<60 && x>0?x+' s':(x/60).toFixed(x%60?1:0)+' min');
}
const paths = {
  tracks:'M7 3v18 M17 3v18 M4 5h16 M4 12h16 M4 19h16',
  map:'M3 5l6-3 6 3 6-3v17l-6 3-6-3-6 3z M9 2v17 M15 5v17',
  list:'M4 5h16v14H4z M4 10h16 M4 15h16 M10 5v14',
  chart:'M4 3v17h17 M8 16v-5 M13 16V4 M18 16V8',
  date:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2 M3 10h18 M8 3v4 M16 3v4',
  tune:'M3 7h3m5 0h10 M3 17h10m5 0h3 M6 7a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M13 17a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0',
  help:'M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0 M9 9a3 3 0 1 1 5 2l-2 2v1 M12 17v.2',
  search:'M3 10.5a7.5 7.5 0 1 0 15 0a7.5 7.5 0 1 0-15 0 M16 16l5 5',
  layers:'M2 8l10-5 10 5-10 5z M3 12l9 5 9-5 M3 16l9 5 9-5',
  right:'M9 5l7 7-7 7', down:'M6 9l6 6 6-6',plus:'M5 12h14M12 5v14',minus:'M5 12h14',
  fit:'M4 9V4h5 M15 4h5v5 M20 15v5h-5 M9 20H4v-5',
  play:'M6 4l14 8-14 8z',pause:'M6 5h4v14H6z M14 5h4v14h-4z',
  switch:'M4 5h16l-3-3 M20 5l-3 3 M20 18H4l3-3 M4 18l3 3 M12 5v13',
  download:'M12 3v12 M7 10l5 5 5-5 M4 16v5h16v-5',close:'M5 5l14 14 M5 19L19 5',
  clock:'M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0 M12 6v6l4 2',
  pin:'M12 22S4 15 4 9a8 8 0 1 1 16 0c0 6-8 13-8 13z M9 9a3 3 0 1 0 6 0a3 3 0 1 0-6 0',
  restrict:'M3 8h18v7H3z M6 15v5 M18 15v5 M5 15l4-7 M12 15l4-7 M18 15l3-5',
  train:'M6 3h12q2 0 2 3v10q0 2-2 2H6q-2 0-2-2V6q0-3 2-3 M4 11h16 M12 3v8 M8 15h1 M15 15h1 M8 18l-3 4 M16 18l3 4',
};
const icon = k => `<svg aria-hidden="true" viewBox="0 0 24 24" fill="${['play','pause'].includes(k)?'currentColor':'none'}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k]}"/></svg>`;
document.querySelectorAll('i[data-icon]').forEach(i=>i.innerHTML=icon(i.dataset.icon));

let data, land, trains=[], stopList=[], selected, station=null, now=27000, playing=false;
let active=[], page='network', showPass=false, servicePage=0, busy=false, maxTime;
let calendar, section=null;
const atlas=new Atlas($('map'),hit=>{
  if (hit.item) selectTrain(hit.item.t.id);
  else if (hit.link) selectSection(hit.link,false);
  else selectStation(hit.k);
});
const stopName=k=>data.stops[k][0];
const origin=t=>stopName(t.calls[0][0]);
const dest=t=>stopName(t.calls.at(-1)[0]);
const badge=t=>`<span class="badge ${t.profile}">${esc(t.name.split(' ')[0])}</span>`;
const delayClass=s=>s>0?'late':s<0?'early':'';
const terminal=t=>t.events.at(-1).arrival - t.calls.at(-1)[1];
const delta=t=>terminal(t)-(data.baseline[t.id]||0);
const shortDate=day=>new Date(day+'T12:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'});
const currentCase=()=>({day:data.day,settings:data.settings,scenario:data.scenario});
let toastTimer;
function notify(msg) {
  clearTimeout(toastTimer);
  $('toast').textContent=msg; $('toast').hidden=false;
  toastTimer=setTimeout(()=>$('toast').hidden=true,5500);
}
async function request(path,payload) {
  const resp=await fetch(path,payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{});
  if (!resp.ok) throw Error((await resp.json()).error || 'Request failed');
  return resp.headers.get('Content-Type')?.startsWith('text/csv')?resp.blob():resp.json();
}

function indexDay() {
  trains=Object.entries(data.trains).map(([id,t])=>{
    t.id=id;
    t.query=clean([t.name,id,...t.calls.filter(c=>c[3]).map(c=>stopName(c[0]))].join(' '));
    return t;
  }).sort((a,b)=>a.calls[0][2]-b.calls[0][2]);
  stopList=Object.keys(data.stops).sort((a,b)=>stopName(a).localeCompare(stopName(b),'hu'));
  atlas.load(data,land);
  $('osmCredit').hidden=!data.mapped;
}
async function simulate(spec, reset=false) {
  if (busy) return;
  busy=true; pause(); $('modal').close();
  document.body.classList.add('loading'); $('busy').hidden=false;
  const newDay=!data || data.day!==spec.day;
  const refresh=newDay || data.settings.running!==(spec.settings?.running||'timetable');
  try {
    const result=await request('/api/run',{...spec,network:refresh,compare:true});
    const oldKey=selected?.id;
    const oldSection=section && keyFor(section.a,section.b);
    data={...data,...result};
    if (refresh) indexDay();
    for (const t of trains) {
      t.events=t.calls.map((c,i)=>({arrival:c[1],departure:i===t.calls.length-1?c[1]:c[2]}));
      for (const [i,e] of (data.events[t.id]||[])) t.events[i]=e;
    }
    indexSections();
    maxTime=Math.ceil(Math.max(86400,...trains.map(t=>t.events.at(-1).arrival))/3600)*3600;
    now=Math.min(now,maxTime);
    if (newDay || reset) {
      const first=data.scenario.delays[0];
      selected=first ? data.trains[first.train] : null;
      station=null;section=null;
      if (first) now=Math.min(maxTime,selected.calls[first.index][2]+first.seconds+5*60);
      else if (data.scenario.restrictions.length) now=data.scenario.restrictions[0].start;
      servicePage=0;
    } else {
      selected=data.trains[oldKey]||null;
      if(refresh && oldSection) section=atlas.edges.get(oldSection);
    }
    $('dateLabel').textContent=shortDate(data.day);
    $('openAtlas').href='/atlas/?day='+encodeURIComponent(data.day);
    $('modeLabel').textContent=data.settings.signal==='fixed'?'Fixed block':'Moving block';
    $('scenarioCount').textContent=Object.values(data.scenario).reduce((n,items)=>n+items.length,0);
    $('busy').textContent='Replaying all services…';
    changePage(); setLayer(atlas.layer);
    if (spec.model && spec.model!==data.model || spec.input_sha256_lf &&
        JSON.stringify(Object.entries(spec.input_sha256_lf).sort())!==JSON.stringify(Object.entries(data.input_sha256_lf).sort()))
      notify('This case used a different model or input files. Showing a new run with the current version.');
  } catch(e) {
    notify(e.message);
    if (!data) {
      $('inspector').innerHTML=`<div class="pad"><h2>Cannot load service day</h2><p>${esc(e.message)}</p><button class="primary" data-action="date">Choose a date</button></div>`;
    }
  } finally {
    busy=false; document.body.classList.remove('loading'); $('busy').hidden=true;
  }
}

// Each pair gives a time and distance fraction. A hold has two times at
// the same position, exactly as in the Python occupation ledger.
function movement(t,i) {
  const e=t.events[i], l=atlas.edges.get(keyFor(t.calls[i][0],t.calls[i+1][0]));
  const path=[[e.departure,0]];
  for (const [m,start,end] of e.signal_holds||[]) path.push([start,m/l.length],[end,m/l.length]);
  path.push([t.events[i+1].arrival,1]);
  return path;
}
function fraction(t,i,s) {
  const path=movement(t,i);
  if(s<=path[0][0]) return 0;
  for(let j=1;j<path.length;j++){
    const [begin,a]=path[j-1], [end,b]=path[j];
    if(s<=end) return a+(b-a)*(s-begin)/(end-begin||1);
  }
  return 1;
}
function position(t) {
  if (now<t.calls[0][2] || now>=t.events.at(-1).arrival) return null;
  let i=0;
  while (t.events[i+1].arrival<=now) i++;
  const part=fraction(t,i,now);
  const scheduled=t.calls[i][2]+part*(t.calls[i+1][1]-t.calls[i][2]);
  return {t,i,part,late:Math.max(0,Math.round(now-scheduled))};
}
function tick(full=false) {
  if (!data) return;
  active=trains.map(position).filter(Boolean).sort((a,b)=>b.late-a.late);
  $('clock').textContent=time(now,true); $('time').value=now;
  $('time').style.setProperty('--progress',now/maxTime*100+'%');
  $('time').setAttribute('aria-valuetext',time(now,true));
  $('counts').innerHTML=`<span><strong>${active.length}</strong>active</span><span><strong>${active.filter(a=>a.late>300).length}</strong>over 5 min late</span><span><strong>${number(trains.length)}</strong>scheduled</span>`;
  if (page==='network') {
    atlas.render(active,selected,station,data.scenario.restrictions.filter(r=>r.start<=now && now<r.end),section);
    if (section) showSection(full); else renderInspector(full);
  }
}
function traffic() {
  const c=$('traffic'), w=c.clientWidth;
  if (!w || !data) return;
  const ctx=c.getContext('2d');
  c.width=w*2; c.height=74; ctx.scale(2,2);
  const bins=Math.max(48,Math.floor(w/4));
  const counts=Array(bins).fill(0);
  for (const t of trains) {
    const start=Math.floor(t.calls[0][2]/maxTime*bins);
    for(let i=start;i<bins && i*maxTime/bins<t.events.at(-1).arrival;i++) counts[i]++;
  }
  const peak=Math.max(1,...counts);
  ctx.fillStyle='#ced0d2';
  counts.forEach((value,i)=>ctx.fillRect(6+i*(w-12)/bins,34,(w-12)/bins-1,-31*value/peak));
  ctx.fillStyle='#c13442';
  for (const d of data.scenario.delays) ctx.fillRect(6+data.trains[d.train].calls[d.index][2]/maxTime*(w-12),2,2,33);
  for (const r of data.scenario.restrictions) ctx.fillRect(6+r.start/maxTime*(w-12),3,Math.max(2,(r.end-r.start)/maxTime*(w-12)),31);
  $('time').max=maxTime;
  const interval=(w<480?8:w<800?6:4)*3600;
  let ticks='';
  for (let s=0;s<maxTime-interval*.9;s+=interval) ticks+=`<span style="left:${s/maxTime*100}%">${time(s)}</span>`;
  $('ticks').innerHTML=ticks+`<span style="left:100%">${time(maxTime)}</span>`;
}
let lastFrame=0, animation;
function frame(stamp) {
  if (!playing) return;
  if (stamp-lastFrame>=60) {
    now=Math.min(maxTime,now+Math.min(250,stamp-lastFrame)/1000*Number($('speed').value));
    lastFrame=stamp; tick();
    if (now>=maxTime) return pause();
  }
  animation=requestAnimationFrame(frame);
}
function pause() {
  playing=false;cancelAnimationFrame(animation);
  $('play').innerHTML=icon('play');$('play').setAttribute('aria-label','Play simulation');
}
function play() {
  if (!data) return;
  if (playing) return pause();
  if (now>=maxTime) now=0;
  playing=true;lastFrame=performance.now();
  $('play').innerHTML=icon('pause');$('play').setAttribute('aria-label','Pause simulation');
  animation=requestAnimationFrame(frame);
}
function jump(s) {pause();now=Math.min(maxTime,Math.max(0,s));tick(true);}
function selectTrain(k,seek=false) {
  selected=data.trains[k];station=null;section=null;showPass=false;
  if (seek && !position(selected)) {
    now=Math.min(selected.events[0].departure+120,selected.events.at(-1).arrival-1);pause();
  }
  if (page!=='network') location.hash='network';
  else tick(true);
  if (seek) atlas.fit();
  $('modal').close();$('matches').hidden=true;$('find').value='';
}
function selectStation(k,focus=false) {
  station=k;selected=null;section=null;$('matches').hidden=true;$('find').value='';
  if (focus) atlas.focus(k);
  tick(true);
}
function changePage() {
  if (!data) return;
  page=['compare','services','sections'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'network';
  for (const link of document.querySelectorAll('nav a')) {
    const on=link.dataset.page===page;
    link.classList.toggle('active',on);$(link.dataset.page).hidden=!on;
    if (on) link.setAttribute('aria-current','page'); else link.removeAttribute('aria-current');
  }
  if (page!=='network') pause();
  if (page==='network') {atlas.redraw();traffic();tick(true);}
  else if (page==='services') {tick();services();}
  else if (page==='sections') sectionsPage();
  else comparison();
  window.scrollTo(0,0);
}
function setLayer(layer) {
  const legends={
    delay:[['#353a3c','≤ 1 min'],['#d98820','1–5 min'],['#c94432','> 5 min']],
    tracks:[['#25282a','Two or more'],['#8a8f92','Single track'],['#aa6626','Inferred']],
    blocks:Object.keys(blockNames).filter(k=>data.spans.some(s=>s.basis===k)).map(k=>[blockColors[k],blockNames[k]]),
    source:[...(data.mapped?[['#3d4244','OpenStreetMap']]:[]),['#996322','GTFS'],['#aaadaf','Straight']]
  };
  $('layerBtn').querySelector('span').textContent=document.querySelector('[data-layer="'+layer+'"]').textContent;
  $('legend').innerHTML=legends[layer].map(([color,label])=>`<span><b style="background:${color}"></b>${label}</span>`).join('');
  $('layers').hidden=true;$('layerBtn').setAttribute('aria-expanded','false');
  atlas.layer=layer;atlas.redraw();
}
function search() {
  const term=clean($('find').value);
  if (!data || !term) {$('matches').hidden=true;return;}
  const result=stopList.filter(k=>clean(stopName(k)).includes(term))
    .sort((a,b)=>Number(clean(stopName(b)).startsWith(term))-Number(clean(stopName(a)).startsWith(term))).slice(0,6);
  const list=trains.filter(t=>clean(t.name+' '+t.id).includes(term)).sort((a,b)=>
    Math.abs(a.calls[0][2]-now)-Math.abs(b.calls[0][2]-now)).slice(0,8);
  $('matches').innerHTML=result.map(k=>`<button data-station="${esc(k)}">${icon('pin')} ${esc(stopName(k))}</button>`).join('')+
    list.map(t=>`<button data-train="${esc(t.id)}">${badge(t)} ${esc(dest(t))}<small>${time(t.calls[0][2])}</small></button>`).join('')||'<p>No matching services or stations</p>';
  $('matches').hidden=false;
}

$('play').onclick=play;
$('time').oninput=e=>jump(Number(e.target.value));
$('plus').onclick=()=>atlas.magnify(1.5);
$('minus').onclick=()=>atlas.magnify(1/1.5);
$('resetView').onclick=()=>atlas.fit();
$('find').oninput=search;
$('find').onfocus=search;
$('find').onkeydown=e=>{
  if (e.key==='Enter') $('matches').querySelector('button')?.click();
  if (e.key==='ArrowDown') {e.preventDefault();$('matches').querySelector('button')?.focus();}
};
$('layerBtn').onclick=()=>{
  $('layers').hidden=!$('layers').hidden;$('layerBtn').setAttribute('aria-expanded',!$('layers').hidden);
};
document.addEventListener('keydown',e=>{
  if (e.key==='Escape') {
    $('matches').hidden=true;$('layers').hidden=true;$('layerBtn').setAttribute('aria-expanded','false');
  }
  if (!data || page!=='network' || $('modal').open || e.target.closest('input,select,button')) return;
  if (e.key===' ') {e.preventDefault();play();}
  if (e.key==='/') {e.preventDefault();$('find').focus();}
});
document.addEventListener('click',e=>{
  if (!e.target.closest('#searchBox')) $('matches').hidden=true;
  if (!e.target.closest('.layer')) {$('layers').hidden=true;$('layerBtn').setAttribute('aria-expanded','false');}
  const link=e.target.closest('[data-train],[data-station],[data-layer],[data-action]');
  if (!link || busy) return;
  const d=link.dataset;
  if (d.train) selectTrain(d.train,true);
  else if (d.station) selectStation(d.station,true);
  else if (d.layer) setLayer(d.layer);
  else if (d.action) action(d);
});
window.onhashchange=changePage;
window.addEventListener('resize',traffic);
