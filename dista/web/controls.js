// Dialogs edit a new scenario. Applying an edit reruns both signal rules.
function modal(title,html) {
  pause();
  $('modal').classList.remove('wide');
  $('modalName').textContent=title;
  $('content').innerHTML=html;
  if (!$('modal').open) $('modal').showModal();
  $('modal').scrollTop=0;
}
function form(title,html,button,apply) {
  modal(title,`<form>${html}<div class="actions"><button type="button" class="outline" data-action="cancel">Cancel</button><button type="submit" class="primary">${button}</button></div><p role="alert" class="late" hidden></p></form>`);
  $('content').querySelector('form').onsubmit=e=>{
    e.preventDefault();
    try {apply(Object.fromEntries(new FormData(e.target)));}
    catch(err){const p=e.target.querySelector('[role=alert]');p.hidden=false;p.textContent=err.message;}
  };
}
const opt=(v,label,chosen)=>`<option value="${esc(v)}" ${String(v)===String(chosen)?'selected':''}>${esc(label)}</option>`;
const num=(label,k,v,min,max)=>`<label>${label}<input required type="number" step="1" min="${min}" max="${max}" name="${k}" value="${v}"></label>`;
const field=(label,k,items)=>`<label>${label}<select name="${k}">${items}</select></label>`;
const clockField=(label,value)=>`<label>${label}<input name="start" type="text" required value="${time(value)}" placeholder="HH:MM" pattern="[0-9]{1,3}:[0-5][0-9]"></label>`;
const clockValue=s=>Number(s.split(':')[0])*3600+Number(s.split(':')[1])*60;
function editScenario(edit) {
  const spec=structuredClone(currentCase());
  edit(spec.scenario);simulate(spec);
}
function delayDialog(at) {
  const t=selected;
  const first=t.calls.findIndex((c,i)=>c[3] && i<t.calls.length-1 && t.events[i].departure>=now);
  const items=t.calls.slice(0,-1).map(([k,a,d,pub],i)=>pub?opt(i,time(d)+' · '+stopName(k),at??Math.max(0,first)):'').join('');
  form('Add a departure delay',`<div>${badge(t)} &nbsp; ${esc(origin(t))} → ${esc(dest(t))}</div>
    ${field('Scheduled departure','index',items)}${num('Extra minutes','minutes',10,1,1440)}
    <div class="note">Added once the train is ready. Later stops can absorb some delay through available timetable margins.</div>`,'Apply delay',
    f=>{
      now=t.calls[+f.index][2]+60;
      editScenario(s=>s.delays.push({train:t.id,index:+f.index,seconds:+f.minutes*60}));
    });
}
function restrictionDialog(at) {
  const t=selected;
  const i=at??position(t)?.i??0;
  const options=t.calls.slice(0,-1).map(([k],j)=>opt(j,stopName(k)+' → '+stopName(t.calls[j+1][0]),i)).join('');
  form('Restrict a section',`${field('Section · both directions','index',options)}
    <div id="linkInfo" class="note"></div>
    ${field('Intervention','type',opt('close','Planned closure','close')+opt('slow','Temporary speed limit',''))}
    <div id="limit" hidden>${num('Speed limit (km/h)','kmh',40,1,200)}</div>
    <div class="grid">${clockField('Start · HH:MM',t.events[i].departure)}${num('Duration (min)','duration',30,1,1440)}</div>
    <div class="note">A closure prevents any overlapping movement. Speed limits apply to trains entering during the selected period.</div>`,
    'Apply restriction',f=>{
      const start=clockValue(f.start),end=start+Number(f.duration)*60;
      if (end>259200) throw Error('The restriction must end by 72:00.');
      now=start;
      editScenario(s=>s.restrictions.push({a:t.calls[+f.index][0],b:t.calls[+f.index+1][0],start,end,kmh:f.type==='close'?0:+f.kmh}));
    });
  const el=$('content').querySelector('form').elements;
  el.type.onchange=()=>$('limit').hidden=el.type.value!=='slow';
  function describe() {
    const j=+el.index.value;
    const link=atlas.edges.get(keyFor(t.calls[j][0],t.calls[j+1][0]));
    $('linkInfo').textContent=`${(link.length/1000).toFixed(2)} km · ${distanceName(link)} · ${link.basis==='assumed'?'single track assumed':link.basis==='overlap'?'inferred passing capacity':'main line assumption'}`;
    el.start.value=time(t.events[j].departure);
  }
  describe();el.index.onchange=describe;
}
function settingsDialog() {
  const s=data.settings;
  const choices=(k,list)=>list.map(([v,label])=>opt(v,label,s[k])).join('');
  form('Model settings',`
    <div class="grid">${field('Signalling','signal',choices('signal',[['fixed','Fixed block'],['moving','Moving block']]))}
    ${field('Dispatch','dispatch',choices('dispatch',[['planned','Planned passes'],['ready','First ready']]))}</div>
    ${field('Track assumptions','tracks',choices('tracks',[['network','Network estimates'],['single','All single · stress test'],['double','All separate directions']]))}
    ${field('Running times','running',choices('running',[['timetable','Timetable · distance shares'],['profile','Route profile · experimental']]))}
    <div class="note">Route profile uses train performance, available line speeds, estimated bends and published gradients to place inferred passes and limit recovery. Published times stay fixed.</div>
    <div class="grid">${field('Background delays','traffic',choices('traffic',[['quiet','None'],['sample','Sample April data']]))}
    ${num('Traffic seed','traffic_seed',s.traffic_seed,0,2147483647)}</div>
    <div class="note">Sample starting and en-route delays from 1–10 April 2026. A seed repeats the same delays for this day across both signalling modes.</div>
    <div class="grid">${field('Fixed layout','blocks',choices('blocks',[['network','Network'],['uniform','Uniform grid']]))}
    ${num('Target block (m)','block_m',s.block_m,250,5000)}</div>
    <div class="note">Network uses the target only for unknown layouts. Uniform applies a grid between station limits. Try 3,000 m for the thesis assumption. Local edits take priority.</div>
    <div class="grid">
    ${num('Gap floor (s)','floor_s',s.floor_s,10,300)}
    ${num('Run recovery (%)','recovery_pct',s.recovery_pct,0,20)}
    ${num('Dwell recovery (%)','dwell_pct',s.dwell_pct,0,100)}
    ${num('Direction change (s)','release_s',s.release_s,0,300)}</div>
    <div class="note">Block length affects fixed separation only. Planned passes allow brief holds for a faster train already approaching.</div>
    <button type="button" class="text" data-action="defaults">Restore model defaults</button>`,'Run simulation',
    f=>{
      for (const k in s) if (typeof s[k]==='number') f[k]=+f[k];
      simulate({...currentCase(),settings:f});
    });
}
function scenarioDialog() {
  const sc=data.scenario;
  function item(label,title,type,i) {
    return `<div class="spread"><div><strong>${esc(label)}</strong><p class="note">${esc(title)}</p></div>
      <button class="square" title="Remove intervention" aria-label="Remove intervention" data-action="remove" data-type="${type}" data-index="${i}">${icon('close')}</button></div>`;
  }
  modal('Scenario',`<p class="eyebrow">${shortDate(data.day)} · ${esc(data.settings.signal)} block</p>
    ${sc.delays.map((d,i)=>{
      const t=data.trains[d.train], c=t.calls[d.index];
      return item(t.name+' → '+dest(t),time(c[2])+' · '+stopName(c[0])+' · '+mins(d.seconds,true),'delays',i);
    }).join('')}
    ${sc.restrictions.map((r,i)=>item(stopName(r.a)+' ↔ '+stopName(r.b),time(r.start)+'–'+time(r.end)+' · '+(r.kmh?r.kmh+' km/h':'Closed'),'restrictions',i)).join('')}
    ${sc.layouts.map((r,i)=>item(stopName(r.a)+' ↔ '+stopName(r.b),'Fixed blocks · '+r.lengths.join(' / ')+' m','layouts',i)).join('')}
    ${sc.delays.length+sc.restrictions.length+sc.layouts.length?'<button class="outline" data-action="reset">Remove all interventions</button>':'<p>No interventions added.</p>'}
    <hr><p>Background delays · ${data.settings.traffic==='sample'?'April sample, seed '+data.settings.traffic_seed:'Off'}</p>
    <button class="text" data-action="settings">Change model settings ${icon('right')}</button>
    <hr><p class="note">Select a service on the map or timetable to add a departure delay or line restriction. Each edit replays the day.</p>
    <div class="menu"><button data-action="board">${icon('list')}Choose a service</button>
    <button data-action="sections">${icon('tracks')}Inspect or change signal spacing</button>
    <button data-action="load">${icon('switch')}Load a saved JSON case</button>
    <button data-action="demo">${icon('train')}Load the Z72 example</button></div>
    <input id="upload" type="file" accept=".json,application/json" hidden>`);
  $('upload').onchange=async e=>{
    const f=e.target.files[0];if (!f) return;
    try {
      if (f.size>65536) throw Error('File exceeds 64 KiB');
      const raw=JSON.parse(await f.text());
      if (!raw.day || !(raw.scenario||raw.settings)) throw Error('Expected a day with scenario or settings in JSON');
      await simulate({day:raw.day,settings:raw.settings||{},scenario:raw.scenario||{},model:raw.model,input_sha256_lf:raw.input_sha256_lf},true);
    } catch(err){$('modal').close();notify(err.message);}
  };
}
function traceDialog() {
  const t=selected;
  const rows=t.events.map((e,i)=>{
    const parts=[];
    if (e.primary) parts.push('Added at departure · '+mins(e.primary));
    if (e.background) parts.push('Sampled starting delay · '+mins(e.background));
    if (e.incident) parts.push('Extra running time · '+mins(e.incident));
    if (e.stop_loss) parts.push('Extra time at stop · '+mins(e.stop_loss));
    if (e.wait) parts.push('Held '+mins(e.wait)+' · '+e.cause);
    if (e.approach) parts.push('Approach wait · '+mins(e.approach));
    if (e.speed_loss) parts.push('Speed restriction · '+mins(e.speed_loss));
    if (e.recovered) parts.push('Recovered '+mins(e.recovered));
    if (!parts.length) return '';
    const blockers=[...new Set([e.blocker,e.ahead].filter(Boolean))];
    return `<h3>${esc(stopName(t.calls[i][0]))}</h3><div class="note">${parts.map(esc).join('<br>')}</div>${signalDetails(e,i)}
      <div class="menu">${blockers.map(k=>rowButton(data.trains[k],'Blocking train')).join('')}</div>`;
  }).join('');
  modal('Delay trace',`<p>${esc(t.name)} · ${esc(dest(t))}</p><p class="note">Trip ${esc(t.id)}. Final delay ${mins(terminal(t))}. Change from control ${mins(delta(t),true)}. Holds show the last reason for waiting. Approach and speed losses refer to the outgoing section.</p>
    ${rows||'<p>This train follows its scheduled times.</p>'}`);
}
function eventDialog(i) {
  const t=selected,c=t.calls[i],e=t.events[i],end=i===t.calls.length-1;
  modal(stopName(c[0]),`<p>${esc(t.name)} · ${c[3]?'Published stop':'Inferred pass'}</p>
    <table><thead><tr><th></th><th>Timetable</th><th>Model</th></tr></thead><tbody>
    <tr><td>Arrival</td><td>${i?time(c[1],true):'–'}</td><td>${i?time(e.arrival,true):'–'}</td></tr>
    <tr><td>Departure</td><td>${end?'–':time(c[2],true)}</td><td>${end?'–':time(e.departure,true)}</td></tr></tbody></table>
    ${signalDetails(e,i)}
    <div class="menu"><button data-action="jump" data-index="${i}">${icon('clock')}Jump to ${time(e.departure,true)}</button>
    ${!end?`<button data-action="runBlocks" data-index="${i}">${icon('tracks')}Inspect next fixed blocks</button>`:''}
    <button data-action="station" data-index="${i}">${icon('pin')}Open station board</button>
    ${!end && c[3]?`<button data-action="delay" data-index="${i}">${icon('plus')}Add delay here</button>`:''}
    ${!end?`<button data-action="restrict" data-index="${i}">${icon('restrict')}Restrict next section</button>`:''}</div>`);
}
function save(blob,filename) {
  const a=document.createElement('a');a.download=filename;a.href=URL.createObjectURL(blob);a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
function action(d) {
  const index=d.index===undefined?undefined:Number(d.index);
  switch (d.action) {
    case 'cancel': $('modal').close();break;
    case 'scenario': scenarioDialog();break;
    case 'load': $('upload').click();break;
    case 'reset': simulate({...currentCase(),scenario:{}});break;
    case 'defaults': simulate({...currentCase(),settings:{}});break;
    case 'demo': simulate({day:'2026-04-15',scenario:{delays:[{train:'31236520_2138.',index:0,seconds:600}]}},true);break;
    case 'remove': editScenario(s=>s[d.type].splice(index,1));break;
    case 'settings': settingsDialog();break;
    case 'clear': selected=null;station=null;section=null;tick(true);break;
    case 'coverage': coverageDialog();break;
    case 'sections': $('modal').close();location.hash='sections';break;
    case 'blocks': inspectBlocks(data.spans[index]); break;
    case 'runBlocks': {
      const start=selected.calls[index][0];
      const l=atlas.edges.get(keyFor(start,selected.calls[index+1][0]));
      inspectBlocks(l.span,l.leading===start?1:-1,selected.events[index].departure);break;
    }
    case 'postJump': $('modal').close();jump(+d.time);atlas.focus(selected.calls[index][0],17); break;
    case 'edge': selectSection(sectionList[index],true);break;
    case 'edgepage': edgePage=index;sectionsPage();window.scrollTo(0,0);break;
    case 'edgezoom': zoomSection();break;
    case 'edgeclose': {
      const {t,i}=section.rides.find(r=>r.end>now)||section.rides[0];
      selected=t;section=null;tick(true);restrictionDialog(i);break;
    }
    case 'focus': atlas.focus(station);break;
    case 'event': eventDialog(index);break;
    case 'station': $('modal').close();selectStation(selected.calls[index][0],true);break;
    case 'jump': $('modal').close();jump(selected.events[index].departure);atlas.focus(selected.calls[index][0]);break;
    case 'trace': traceDialog();break;
    case 'delay': delayDialog(index);break;
    case 'restrict': restrictionDialog(index);break;
    case 'prev': case 'next': servicePage+=d.action==='next'?1:-1;services();window.scrollTo(0,0);break;
    case 'board':
      $('modal').close();$('filter').value=station?stopName(station):'';$('which').value='all';
      servicePage=0;location.hash='services';if (page==='services') services();break;
    case 'date':
      form('Service day',`<label>Date<input type="date" name="day" required ${calendar?'min="'+calendar[0]+'" max="'+calendar[1]+'"':''} value="${data?.day||'2026-04-15'}"></label>
        <div class="note">Changing the date clears interventions tied to the previous timetable. ${calendar?'The active calendar runs from 1 December 2025 to 27 September 2026.':''}</div>`,
        'Load timetable',f=>simulate({day:f.day,settings:data?.settings||{},scenario:f.day===data?.day?data.scenario:{}},true));break;
    case 'export':
      modal('Export run',`<p class="note">Save the setup to replay this case, or export the full event record to analyse scheduled and simulated times in seconds.</p>
        <div class="menu"><button data-action="json">${icon('download')}Scenario and results · JSON</button>
        <button data-action="csv">${icon('download')}All stop events · CSV</button>
        <button data-action="blockCSV" ${data.settings.signal==='moving'?'disabled':''}>${icon('download')}Fixed block occupations · CSV</button></div>`);break;
    case 'json': {
      const {model,feed,input_sha256_lf,audit,metrics,other}=data;
      const result={...currentCase(),model,feed,input_sha256_lf,audit,metrics,alternative_signal_metrics:other};
      save(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}),'dista-'+data.day+'.json');
      $('modal').close();break;
    }
    case 'csv':
      $('modal').close();
      request('/api/export',currentCase()).then(blob=>save(blob,'dista-events-'+data.day+'.csv')).catch(e=>notify(e.message));break;
    case 'blockCSV':
      $('modal').close();
      request('/api/blocks',currentCase()).then(blob=>save(blob,'dista-blocks-'+data.day+'.csv')).catch(e=>notify(e.message));break;
  }
}
$('close').onclick=()=>$('modal').close();
$('dateBtn').onclick=()=>action({action:'date'});
$('clock').onclick=()=>form('Jump to time',clockField('Service time · HH:MM',now)+
  `<p class="note">After midnight, use 24:00 or later. This run ends at ${time(maxTime)}.</p>`,'Jump',f=>{
    const s=clockValue(f.start);
    if (s>maxTime) throw Error('Time exceeds the service day.');
    $('modal').close();jump(s);
  });
$('exportBtn').onclick=()=>action({action:'export'});
$('scenarioBtn').onclick=scenarioDialog;
$('settingsBtn').onclick=settingsDialog;
$('help').onclick=()=>modal('Using DISTA27',`<h3>Replay a service day</h3>
  <p>Press space to play or pause, drag the time slider, or click the clock. The histogram shows train activity. Red marks show your interventions. Times above 24:00 belong to the same service day.</p>
  <h3>Inspect a journey</h3><p>Zoom with the wheel or pinch. Select a marker or press / to search. Select a stop for exact times, or open Delay trace for a train’s holds and recovery. The map shows simulated positions.</p>
  <h3>Try a disruption</h3><p>The Z72 example adds ten minutes at Budapest-Nyugati. Clear it under Scenario, then delay any service, close a section or impose a speed limit. Compare uses a separate control for each signalling rule.</p>
  <h3>Read the map</h3><p>Select a link or open Sections to find low-frequency routes. Capacity is estimated from main lines and timetable overlaps. Identified single-track sections can span several halts. Map shapes use OpenStreetMap rail paths where available, then GTFS fragments or straight lines.</p>
  <h3>Inspect fixed blocks</h3><p>In Sections, select the block source for any link. Step between trains or edit lengths in metres. The control keeps the original layout. In the Fixed blocks layer, zoom in on a selected section to see ticks for the first direction.</p>
  <p>Markers can overlap at national scale. Zoom in or use the service list. These results are for research only.</p>
  <small>MÁV GTFS · Made with Natural Earth · DISTA27</small>`);
async function start() {
  try {
    const [base,spec]=await Promise.all([request('/land.json'),request('/api/initial')]);
    land=base;calendar=spec.calendar;
    await simulate(spec,true);
  } catch(e) {$('busy').textContent='Unable to start. '+e.message;}
}
start();
