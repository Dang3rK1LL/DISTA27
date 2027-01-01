import {network,geography,schedule,offline,degrees,delta,along,closest,tripPath,clamp,pair} from './geography.js';
import {MapView} from './view.js';
import {icon,symbols} from './icons.js';
import {signalTitle} from './overlay.js';
import {chainage,km,limitLabel} from './route.js';
import {Profile} from './profile.js';
import {accessNote,duration,journeyFinder,clean,esc,time,readClock} from './journeys.js';

const $=id=>document.getElementById(id);
const fmt=n=>n.toLocaleString('en-GB');
const dayText=s=>new Date(s+'T12:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'});
const place=id=>net.stations.get(id).name;
const dateRange=['2025-12-01','2026-09-27'];
const layers={tracks:'Tracks',tunnels:'Tunnel traces & markers',crossings:'Road bridges & level crossings',stations:'Station names',signals:'Mapped signals',posts:'Published chainages',relief:'Terrain relief',buildings:'Buildings & trees',train:'Stationary scale train'};
let net,v,active,tab='departures',clock=7*3600+30*60,bookmark='',profile,reverse=false;
const historyStack=[];
let lastQuery=null;
const panel=$('panel');
const stops=[
  ['hu','Hungary','country'],['3639','Déli','station',254,.94,.55],
  ['3640','Kelenföld','track',432,-.87,.64],
  ['3644','Bicske','hills',13200,-.39,.66],
  ['3393','Balaton','lake',1870,2.77,.5],
  ['298','Danube Bend','hills',6700,-.7,.64]
];
function showPlaces(){
  $('places').innerHTML=stops.filter(([k])=>k==='hu'||net.stations.has(k)).map(([k,name,symbol])=>
    `<button data-spot="${k}" class="${k===bookmark?'active':''}" aria-pressed="${k===bookmark}">${icon(symbol)}${name}</button>`).join('');
}
function frame(){
  const p=v.pose;
  const [lon,lat]=degrees(p.x,p.z);
  $('coords').textContent=lat.toFixed(5)+'° N   '+lon.toFixed(5)+'° E';
  $('compass').firstElementChild.style.transform='rotate('+p.yaw+'rad)';
  const target=v.metres*(v.w<765?54:92),f=10**Math.floor(Math.log10(target));
  const size=f*([5,2,1].find(n=>n*f<=target)||1);
  $('scale').firstElementChild.textContent=size<1000?size+' m':(size/1000)+' km';
  $('scale').lastElementChild.style.width=(size/v.metres)+'px';
}
function gotoSpot(id,animate=true){
  historyStack.length=0;
  const found=stops.find(([k])=>k===id);
  if(!found)return;
  bookmark=id;showPlaces();
  if(id==='hu'){
    select(null);v.frame(v.geo.border);return;
  }
  if(id==='3644'&&net.edges.has(pair('3644','3645'))){
    openLink(net.edges.get(pair('3644','3645')),id);
    return;
  }
  const s=net.stations.get(id);
  tab='departures';select(s);
  v.jump(s.p,...found.slice(3),animate);
}
function heading(eyebrow,title,sub){
  const back=historyStack.length?`<button class="sq return" data-do="back" aria-label="Back to previous selection">${icon('back')}</button>`:'';
  return `<div class="title"><div class="row">${back}<p class="eyebrow">${esc(eyebrow)}</p>
    <button class="sq close" data-do="close" aria-label="Close selection">${icon('close')}</button></div>
    <h1>${esc(title)}</h1>${sub?'<div class="caption">'+sub+'</div>':''}</div>`;
}
function station(s){
  const type=s.meeting==='halt'?'Passenger halt':s.board.length?'Station':'Operating point';
  const title=heading(type+' · '+s.id,s.name,
    fmt(s.board.length)+' timetable calls · '+s.links.length+(s.links.length===1?' adjacent link':' adjacent links'));
  const arrivals=tab==='arrivals';
  const entries=s.board.filter(r=>arrivals?r.i>0:!r.terminal)
    .map(r=>({...r,sec:arrivals?r.arrival:r.departure})).sort((a,b)=>a.sec-b.sec);
  const tabs=`<div class="tabs">${[['departures','Departures'],['arrivals','Arrivals'],['tracks','Tracks']].map(([key,title])=>
    `<button data-tab="${key}" class="${key===tab?'active':''}">${title}</button>`).join('')}</div>`;
  const head=`<div class="clock row"><span class="eyebrow">GTFS timetable</span><button data-do="time">${icon('clock')}${time(clock)}</button></div>`;
  if(tab==='tracks'||!s.board.length)return title+tabs+stationTracks(s);
  const rows=entries.map(({t,sec,i})=>{
    const end=place(t.calls.at(arrivals?0:-1)[0]);
    const note=accessNote(t,i);
    return `<button data-trip="${esc(t.id)}" data-sec="${sec}" data-call="${i}" class="ride" title="${esc(t.name+' · '+end)}"><time>${time(sec)}</time><span>${esc(end)}${note?'<small>'+esc(note)+'</small>':''}</span><b>${esc(t.name.split(' ')[0])}</b>${icon('right')}</button>`;
  }).join('');
  return title+tabs+head+`<div class="scroll rows">${rows||'<p class="caption">No scheduled '+tab+' here.</p>'}</div>
    <div class="panelFoot row"><span class="caption">${entries.length} ${tab} · scheduled</span><button data-do="model" title="About the scale train">Model ${icon('help')}</button></div>`;
}
function select(item,callIndex){
  active=v.selected=item;v.path=null;v.cursor=null;profile.close();
  panel.hidden=!item;
  v.focusStation(item?.type==='station'?item:null);
  if(!item)panel.replaceChildren();
  else if(item.type==='station'){
    panel.innerHTML=station(item);
    const rows=panel.querySelector('.rows');
    if(rows){
      const next=[...rows.children].find(r=>+r.dataset.sec>=clock);
      rows.scrollTop=next?next.offsetTop-rows.offsetTop:rows.scrollHeight;
    }
  }else if(item.type==='trip'){
    const path=tripPath(net,item);
    panel.innerHTML=service(path,callIndex);
    v.path=path;
    const stop=path.calls.find(r=>r.i===callIndex);
    profile.show(path,stop?.at||0);
    const row=panel.querySelector('.chosen');
    if(row)row.parentElement.scrollTop=row.offsetTop-row.parentElement.offsetTop-24;
  }else if(item.type==='link'){
    const path=sectionPath(item,reverse);
    panel.innerHTML=linkCard(item,path);
    profile.show(path,path.total*.5);
  }else if(item.type==='signal')panel.innerHTML=signalCard(item);
  else if(item.type==='post')panel.innerHTML=postCard(item);
  else if(item.type==='tunnel')panel.innerHTML=tunnelCard(item);
  else if(item.type==='table')panel.innerHTML=tableCard(item);
  else if(item.type==='overpass'||item.type==='crossing')panel.innerHTML=crossingCard(item);
  else if(item.type==='rail'||item.type==='platform')panel.innerHTML=trackCard(item);
  v.layout();
}
const coord=([lon,lat])=>lat.toFixed(5)+'° N · '+lon.toFixed(5)+'° E';
const info=(label,value)=>`<div class="detail"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`;
const listRow=(kind,id,title,detail,mark='')=>`<button class="listRow" data-${kind}="${esc(id)}"><span>${esc(title)}
  <small>${esc(detail)}</small></span>${mark?'<b>'+esc(mark)+'</b>':''}${icon('right')}</button>`;
const source=(caption,url)=>url?.startsWith('https://')?
  `<a class="source" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(caption)}${icon('external')}</a>`:
  `<p class="caption">${esc(caption)}</p>`;
const osmLink=(kind,id)=>source('OpenStreetMap · '+kind+' '+id,'https://www.openstreetmap.org/'+kind+'/'+id);
function lineName(l){return l.line?'Line '+l.line:'Rail link';}
function trackName(l){
  const n=l.documented||l.tracks;
  return n+' track'+(n>1?'s':'')+(l.documented?'':' est.');
}
function placeName(l,side){return place(side?l.b:l.a);}
function stationTracks(s){
  const tunnels=[...new Set(s.links.flatMap(alongLink))];
  const tables=v.geo.tables.near(...s.p,1500).filter(t=>delta(t.p,s.p)<=1500)
    .sort((a,b)=>delta(a.p,s.p)-delta(b.p,s.p));
  const bridges=v.geo.streets.near(...s.p,750).filter(t=>t.type==='overpass'&&delta(t.p,s.p)<=750)
    .sort((a,b)=>delta(a.p,s.p)-delta(b.p,s.p));
  const t=s.links.map(l=>{
    const next=l.a===s.id?l.b:l.a;
    return listRow('link',l.id,place(next),lineName(l)+' · '+trackName(l)+' · '+km(l.metres),l.road?.speed?limitLabel(l.road):'');
  }).join('');
  const signals=v.geo.signals.near(...s.p,750).filter(q=>delta(q.p,s.p)<=750&&q.form)
    .sort((a,b)=>delta(a.p,s.p)-delta(b.p,s.p));
  const rows=s.register.map(r=>{
    const doc=net.data.signalSources[r.source];
    const label=[r.code||'Limit',chainage(r.metres),r.track&&r.track+' track',r.side&&r.side+' side'].filter(Boolean).join(' · ');
    return source(label+' · p. '+r.page,doc.url+'#page='+r.page);
  });
  return `<div class="scroll details"><h3>Adjacent links</h3>${t}
    <p class="caption">Choose a link for speeds, block lengths and the distance profile.</p>
    ${tunnels.length?'<h3>Tunnels along these links</h3>'+tunnels.map(tunnelRow).join(''):''}
    ${bridges.length?'<h3>Overpasses within 750 m</h3>'+bridges.map(t=>listRow('overpass',t.id,bridgeName(t),roadKind(t)+' · way '+t.id,Math.round(delta(t.p,s.p))+' m')).join(''):''}
    ${tables.length?'<h3>Yard equipment within 1.5 km</h3>'+tables.map(t=>listRow('table',t.id,tableName(t),t.connections.length+' mapped track ends',Math.round(delta(t.p,s.p))+' m')).join(''):''}
    ${rows.length?'<h3>Station instructions</h3><div class="refs">'+rows.join('')+'</div>':''}
    <h3>Mapped equipment nearby</h3>
    <p class="caption">Identified signal types within 750 m. Neighbouring lines can share this area.</p>
    ${signals.map(q=>listRow('signal',q.id,q.ref||signalTitle(q),q.kind.replaceAll('_',' ')+' · '+q.form,Math.round(delta(q.p,s.p))+' m')).join('')||'<p class="caption">No identified signal type within 750 m.</p>'}
    <h3>Location</h3><p class="caption">GTFS · ${coord([s.originalLon,s.originalLat])}</p>
    <p class="caption">Map marker · ${coord([s.lon,s.lat])}</p>
    <p class="caption">${esc(s.source||'Station classification unavailable')}</p></div>`;
}

function sectionPath(l,backward) {
  const a=backward?l.b:l.a,b=backward?l.a:l.b;
  return {legs:[{l,rev:backward,start:0,end:l.metres}],total:l.metres,
    calls:[{s:net.stations.get(a),at:0},{s:net.stations.get(b),at:l.metres}]};
}
function spanFacts(span,backward){
  const limits=backward?span.reverse:span.forward,dir=backward?1:0;
  const start=place(span.nodes.at(backward?-1:0)),end=place(span.nodes.at(backward?0:-1));
  let rows='';
  if(span.mirrored&&backward)rows='<p class="caption">No published block sequence in this direction.</p>';
  else if(limits?.length&&span.chainages?.length){
    const chain=span.chainages[dir];
    for(let i=0;i<limits.length;i++){
      const mark=chain[i];
      const m=backward?span.distances.at(-1)-limits[i]:limits[i];
      const point=span.marks.find(q=>q.chain===mark&&q.m===m);
      if(i){
        const estimated=chain[i-1]==null||mark==null||span.basis!=='posts'&&span.basis!=='station';
        const len=limits[i]-limits[i-1];
        rows+=`<div class="interval">${fmt(len)} m${estimated?' est.':''}</div>`;
      }
      if(point)rows+=`<button class="mark" data-post="${point.id}"><i></i><b>${chainage(mark)}</b>${point.kind} ${icon('right')}</button>`;
      else rows+='<span class="caption">Undocumented boundary</span>';
    }
  }else rows=`<p class="caption">${span.basis==='station'?'Station spacing.':'Individual signals are undocumented here.'} No intermediate posts are placed from the spacing assumption.</p>`;
  const refs=span.references?.length?span.references:[[span.source,span.url]];
  return `<h3>Signal span</h3><p class="caption">${esc(start)} → ${esc(end)}</p>
    <div class="register">${rows}</div><div class="refs">${refs.map(([title,url])=>source(title,url)).join('')}</div>`;
}

function linkCard(l,path){
  const tunnels=alongLink(l);
  const [a,b]=path.calls.map(q=>q.s);
  const r=l.road||{},grades=r.slopes||[],radii=(r.radii||[]).filter(n=>n>0);
  const open=heading(lineName(l)+' · '+trackName(l),a.name+' → '+b.name,
    km(l.metres)+' · '+(l.tariff?'Tariff distance':'Estimated distance'));
  const grad=grades.map(([u,w,g,ref,url])=>{
    const start=reverse?l.metres-w:u,end=reverse?l.metres-u:w;
    const value=reverse?-g:g;
    return {start,row:`<button class="grade" data-distance="${(start+end)/2}"><b>${value>0?'+':''}${value}‰</b>
      <span>${fmt(start)} – ${fmt(end)} m</span>${icon('right')}</button>`,ref,url};
  }).sort((a,b)=>a.start-b.start);
  const links=new Map(grad.map(r=>[r.url,r.ref]));
  const spanReverse=l.span.nodes.indexOf(a.id)>l.span.nodes.indexOf(b.id);
  const chosen=r.motor_speed||(r.rinf_speed&&r.line_speed&&r.rinf_speed!==r.line_speed);
  return open+`<div class="pair">
    <button class="outline" data-do="reverse">Reverse</button>
    <button class="primary" data-do="along">${icon('track')}Track view</button></div>
    <div class="scroll details">
    <h3>Permitted speeds</h3>
    ${r.line_speed?info(r.motor_speed?'Locomotive':'Line maximum',r.line_speed+' km/h'):''}
    ${r.motor_speed?info('Motor coach',r.motor_speed+' km/h'):''}
    ${r.rinf_speed?info('ERA section',r.rinf_speed+' km/h'):''}
    ${chosen?info('Profile estimate',limitLabel(r)):''}
    ${r.speed?'<p class="caption">Local restrictions may be lower. '+(chosen?'The model uses the lower figure.':'')+'</p>':'<p class="caption">No matched speed. The timetable supplies no limit.</p>'}
    ${r.speed_source?source(r.speed_source,r.speed_url):''}
    ${r.reference?source('ERA · '+r.reference,r.era_record?'https://zenodo.org/records/'+r.era_record:''):''}
    ${tunnels.length?'<h3>Railway tunnels</h3>'+tunnels.map(tunnelRow).join(''):''}
    ${spanFacts(l.span,spanReverse)}
    <h3>Gradient &amp; curves</h3>
    ${grad.length?'<p class="caption">Signed gradients in this direction. Distances from '+esc(a.name)+'.</p>'+grad.map(v=>v.row).join('')+
      '<div class="refs">'+[...links].map(([url,ref])=>source(ref,url)).join('')+'</div>':'<p class="caption">No signed gradient intervals on this link.</p>'}
    ${r.interval?info('Peak rise / fall', (reverse?r.fall:r.rise)+' / '+(reverse?r.rise:r.fall)+'‰')+
      '<p class="caption">'+esc(r.interval+' · '+r.annex)+'</p>':''}
    ${radii.length?info('Smallest estimated radius',fmt(Math.round(Math.min(...radii)))+' m'):''}
    <h3>Track evidence</h3>
    ${info('Route drawing',({osm:'OpenStreetMap',shape:'GTFS fragment',chord:'Straight estimate',direct:'Straight estimate'})[l.evidence]||'Estimated')}
    ${info('Track count',trackName(l))}
    <p class="caption">${esc(l.trackSource||'Inferred from network or timetable')} · ${esc(l.tariff||'Distance estimated')}</p>
    ${listRow('station',a.id,a.name,'Start of link')+listRow('station',b.id,b.name,'End of link')}</div>`;
}

const registered=t=>t.record?.length_m;
const tunnelById=id=>v.geo.ways.get(Number(id))?.structure;
const tunnelTitle=t=>t.name||t.record?.section||t.title;
function tunnelRow(t){
  const r=t.record;
  const note=r?'Line '+r.line+' · '+chainage(r.start_m)+' – '+chainage(r.end_m):'Mapped alignment';
  return listRow('tunnel',t.id,tunnelTitle(t),note,r?r.length_m+' m':'');
}
function tunnelList(){
  const all=v.geo.tunnels.all.filter(registered)
    .sort((a,b)=>parseInt(a.line)-parseInt(b.line)||a.record.start_m-b.record.start_m);
  modal('Railway tunnels',`<p>${all.length} VPE tunnels matched to mapped tracks. Select a tunnel to visit its portals.</p>
    ${all.map(tunnelRow).join('')}
    <p>The Sáta – Kiskapud tunnel on line 87 is listed by VPE. The map marks its railway as disused, so it is kept outside the active track layer.</p>`);
}
function tunnelCard(t){
  const r=t.record,portals=t.portals;
  const selected=t.id===8074705;
  const height=r?(r.height_min_m===r.height_max_m?r.height_min_m.toFixed(2):r.height_min_m.toFixed(2)+'–'+r.height_max_m.toFixed(2))+' m':'';
  const geometryDiff=r&&Math.abs(t.metres-r.length_m)>Math.max(4,r.length_m*.08);
  const title=heading((t.line?'Line '+t.line+' · ':'')+'Tunnel',t.title,esc(r?.section||'Mapped underground alignment'));
  const buttons=portals.map((q,i)=>{
    const label=selected?(i?'Kelenföld end':'Déli end'):'Portal '+(i+1);
    return `<button data-portal="${i}" class="outline">${icon('tunnel')}${label}</button>`;
  }).join('');
  return title+`<div class="scroll details">
    <div class="portalActions">${buttons}</div>
    <button class="primary fill" data-do="centre">${icon('frame')}Whole tunnel</button>
    ${r?`<h3>Infrastructure register</h3>
      ${info('Length',r.length_m+' m')}
      ${info('Chainage',chainage(r.start_m)+' – '+chainage(r.end_m))}
      ${info('Height above rail',height)}
      ${source('VPE 2025/26 · 10B annex 2.4.4 · p. 1','https://vpe.kti.hu/wp-content/uploads/2026/04/husz-2025-2026-10b-sz-modositas-2.zip')}
      ${selected?`<p class="caption">Two tracks share one horseshoe bore. MÁV gives 360.80 m. The network statement rounds it to 361 m.</p>
          ${source('MÁV · Déli engineering brief · p. 19','https://beszerzes.mavcsoport.hu/sites/default/files/upload/public-procurement/document/public/szerzodes_kis_gellerthegy.pdf#page=19')}`:''}
      ${Math.abs(r.end_m-r.start_m-r.length_m)>1?'<p class="caption">The published length differs from the chainage difference. Both are shown as listed.</p>':''}`:''}
    <h3>Map geometry</h3>
    ${portals.length===2?info('Mapped path',Math.round(t.metres)+' m est.') : info('Mapped openings',portals.length)}
    <p class="caption">The dashed line follows the underground track. Portal shapes, wall details and ground height are illustrative. ${geometryDiff?'Mapped endpoints disagree with the published length. Treat these portal positions as approximate.':''}</p>
    <div class="refs">${t.ways.map(id=>osmLink('way',id)).join('')}
    ${r?source('ERA · '+r.era_tunnel_ids,'https://zenodo.org/records/24899606'):''}</div>
    </div><div class="panelFoot"><button class="outline fill" data-do="tunnels">All registered tunnels ${icon('right')}</button></div>`;
}
function portalView(t,i){
  const q=t.portals[i];if(!q)return;
  const yaw=-Math.PI/2-q.angle+.22;
  const range=innerWidth<765?62:78;
  v.jump(q.p,range,yaw,.31);
  panel.querySelectorAll('[data-portal]').forEach(b=>b.classList.toggle('active',+b.dataset.portal===i));
}
function railName(t){
  if(t.type==='platform')return (t.edge?'Platform edge':'Platform')+(t.ref?' '+t.ref:'');
  if(t.bridge)return t.bridgeName||'Railway bridge';
  if(t.cover)return t.cover==='building_passage'?'Building passage':'Covered track';
  const kinds={tram:'Tram track',narrow_gauge:'Narrow-gauge track',light_rail:'Light railway',rail:'Railway track'};
  return (kinds[t.kind]||'Track')+(t.ref?' · '+t.ref:'');
}
function trackCard(l){
  const platform=l.type==='platform';
  const related=nearbyLinks(l);
  return heading('Mapped '+(platform?'platform':'track'),railName(l),'OpenStreetMap · way '+l.id)+
    `<div class="scroll details">
    ${info(platform?'Outline length':'Mapped length',Math.round(l.length)+' m est.')}
    ${!platform?`${l.ref?info('Reference',l.ref):''}${l.service?info('Use',l.service):''}
      ${info('Gauge',l.gauge?l.gauge+' mm':'Unknown')}
      ${info('Electrification',l.power?l.power.replaceAll('_',' '):'Unknown')}
      ${l.posted?info('Mapped speed tag',l.posted+(/^\d+$/.test(l.posted)?' km/h':'')):''}
      ${l.buffers?info('Buffer stops',l.buffers===3?'2 mapped':'1 mapped'):''}`:''}
    <p class="caption">${platform?'The timetable does not assign a service to this particular platform.':'A map tag describes an individual piece of track. Operational speeds and signal spans come from separate line references.'}</p>
    ${osmLink('way',l.id)}
    ${l.ends?.map(endDetails).join('')||''}
    ${l.overpasses?.map(t=>listRow('overpass',t.id,bridgeName(t),roadKind(t)+' above this track')).join('')||''}
    ${related.length?'<h3>Nearby timetable links</h3><p class="caption">Proximity does not establish a train’s assigned track.</p>'+related.map(q=>listRow('link',q.id,place(q.a)+' – '+place(q.b),lineName(q))).join(''):''}</div>`;
}
const footways=['footway','steps','corridor','pedestrian','path'];
const roadKind=t=>footways.includes(t.kind)?'Footbridge':t.kind==='cycleway'?'Cycle bridge':'Road bridge';
const bridgeName=t=>t.name||roadKind(t);
function crossingCard(t){
  const bridge=t.type==='overpass';
  const tracks=bridge?t.below:t.rails;
  const label=bridge?roadKind(t):'Level crossing';
  const deli=bridge&&t.id===60255961;
  return heading(bridge?'Above the railway':'At rail level',bridge?bridgeName(t):label,coord(degrees(...t.p)))+
    `<div class="scroll details">
    ${bridge?info('Mapped segment',Math.round(t.length)+' m est.')+info('Type',label):info('Map tag',t.kind.replaceAll('_',' '))}
    <p class="caption">${bridge?'A mapped bridge crosses the railway here. Street connections follow the map. Heights, approach slopes, widths and supports are illustrative.':'The road and rail share a crossing node. Its surface is illustrative. Barrier positions and operating rules are unknown.'}</p>
    ${deli?'<p class="caption">The station instructions identify the Márvány utca overpass by points 48 and 34.</p>'+source('MÁV · Budapest-Déli · p. 16','https://www.mavcsoport.hu/sites/default/files/upload/page/budapest-deli_0.pdf#page=16'):''}
    ${bridge?osmLink('way',t.id):osmLink('node',t.id)+osmLink('way',t.road)}
    ${t.ends?.map(e=>`<p class="caption">${e.kind==='unresolved'?'No connecting street is mapped at this end.':('This end meets a mapped '+esc(e.kind)+'.')}</p>
        ${osmLink('node',e.node)}${e.way?osmLink('way',e.way):''}`).join('')||''}
    <h3>Mapped railway segments</h3>
    ${tracks.map(k=>listRow('rail',k,railName(v.geo.ways.get(k)),'OpenStreetMap · way '+k)).join('')}
    </div>`;
}
function tableName(t){
  return t.kind==='turntable'?'Turntable':'Transfer table';
}
function tableCard(t){
  const round=t.kind==='turntable';
  return heading('Mapped yard equipment',tableName(t),coord(degrees(...t.p)))+
    `<div class="scroll details">
    <p class="caption">${round?'A short bridge rotates to line up with one of the radial tracks.':'A sliding bridge carries vehicles sideways between parallel tracks.'}
    The pit outline is mapped. The bridge position and details are illustrative. No through route is assumed.</p>
    ${osmLink('way',t.id)}
    <h3>Mapped track ends · ${t.connections.length}</h3>
    ${t.connections.map(e=>listRow('rail',e.way,railName(v.geo.ways.get(e.way)),'Node '+e.node,'↗')).join('')||'<p class="caption">No mapped track ends share the outline.</p>'}
    </div>`;
}
function endDetails(end){
  const labels={construction:'Under construction',abandoned:'Abandoned',disused:'Disused',
    proposed:'Proposed',razed:'Removed',demolished:'Demolished',dismantled:'Dismantled'};
  const related=end.connections.map(([kind,id])=>{
    const table=v.geo.byTable.get(id);
    if(table)return listRow('table',id,tableName(table),'OpenStreetMap · way '+id);
    return source((labels[kind]||kind)+' · way '+id,'https://www.openstreetmap.org/way/'+id);
  }).join('');
  const label=end.kind==='buffer_stop'?'Buffer stop':'Mapped track end';
  return `<h3>${label}</h3><button data-end="${end.node}" class="outline fill">${coord(degrees(...end.p))}</button>
    ${osmLink('node',end.node)}
    ${related||end.kind==='buffer_stop'?related:'<p class="caption">The mapped track ends here. No onward connection was inferred.</p>'}`;
}
function nearbyLinks(line){
  const p=along(line,line.length*.5).slice(0,2);
  return v.net.links.near(...p,230).map(l=>({l,d:closest(l,...p).dist}))
    .filter(q=>q.d<230).sort((a,b)=>a.d-b.d).slice(0,4).map(q=>q.l);
}
function alongLink(l){
  const [x0,z0,x1,z1]=l.box;
  const candidates=v.geo.tunnels.near((x0+x1)/2,(z0+z1)/2,Math.max(x1-x0,z1-z0)/2+50);
  return candidates.filter(t=>t.record&&t.portals.every(q=>closest(l,...q.p).dist<38));
}

function signalCard(s){
  return heading('Mapped equipment',s.ref?'Signal '+s.ref:'Signal point',esc(signalTitle(s)))+
    `<div class="scroll details">${info('Function',s.kind.replaceAll('_',' '))}
    ${info('Form',s.form||'Unspecified')}${info('Side',s.side||'Unspecified')}
    ${info('OSM way direction',s.direction||'Unspecified')}
    ${s.chain?info('Mapped km mark',s.chain):''}
    <h3>Mapped position</h3><p class="mono caption">${coord([s.lon,s.lat])}</p>
    ${osmLink('node',s.id)}
    <p class="caption">This position comes from a mapped point. The mast and its offset are illustrative. No live signal aspect is shown.</p></div>
    <div class="panelFoot"><button class="primary fill" data-do="closeup">Look closer</button></div>`;
}
function postCard(m){
  const s=m.span;
  return heading('Published chainage',m.kind+' · '+chainage(m.chain),'Approximate map position')+
    `<div class="scroll details"><p class="caption">The document gives the distance along the railway. The map projects that distance onto a representative path. It does not locate the individual mast.</p>
    ${spanFacts(s,m.rev)}
    ${listRow('link',m.link.id,lineName(m.link),placeName(m.link,false)+' – '+placeName(m.link,true))}</div>`;
}

function service(path,callIndex){
  const {t,calls,total}=path;
  const head=heading(t.operator+' · '+calls.length+' stops · '+duration(calls.at(-1).arr-calls[0].dep),t.name,
    esc(calls[0].s.name+' → '+calls.at(-1).s.name));
  return head+`<div class="pair"><button data-do="centre" class="outline">${icon('frame')}Route</button>
    <button data-do="along" class="primary">${icon('track')}Track view</button></div>
    <div class="row tripHead"><span class="eyebrow">Published stops</span><span class="mono caption">${km(total)} est.</span></div>
    <div class="scroll tripList">${calls.map(({s,i,arr,dep,at},j)=>{
      const showDwell=dep>arr&&j!==0&&j!==calls.length-1;
      const note=accessNote(t,i);
      return `<button data-distance="${at}" class="call ${i===callIndex?'chosen':''}" title="View this stop">
        <time>${time(j===0?dep:arr)}</time><i></i>
        <span>${esc(s.name)}${showDwell?'<small>Departs '+time(dep)+' · '+duration(dep-arr)+' stop</small>':''}
        ${note?'<small>'+esc(note)+'</small>':''}</span></button>`;
    }).join('')}</div><div class="panelFoot">
      ${t.range?'<div class="row tripActions"><button data-do="journey">Other departures</button><button data-do="whole">Full train route</button></div>':''}
      <p class="caption">GTFS · ${esc(t.id)} · Scheduled calls only</p></div>`;
}

function findJourney(){
  const origin=active?.type==='station'&&active.board.length?active.id:null;
  const initial=origin?{from:origin,to:lastQuery?.from===origin?lastQuery.to:null,after:clock}:lastQuery||{after:clock};
  journeyFinder(net,modal,{...initial,day:dayText(net.data.day)},(t,i,j,query)=>{
    lastQuery=query;
    inspect({...t,range:[i,j]},i);
  });
}

function remember(){
  if(!active)return;
  historyStack.push({active,pose:{...v.pose},tab,bookmark,reverse,metres:profile.m,
    mode:profile.mode,follow:profile.follow,scroll:panel.querySelector('.scroll')?.scrollTop});
  if(historyStack.length>12)historyStack.shift();
}
function back(){
  if(!historyStack.length)return closePanel();
  const saved=historyStack.pop();
  tab=saved.tab;bookmark=saved.bookmark;reverse=saved.reverse;
  showPlaces();
  select(saved.active);
  if(profile.path&&saved.metres!=null){
    profile.setMode(saved.mode);
    profile.track(saved.follow,false);
    profile.move(saved.metres,false);
  }
  if(saved.scroll!=null&&panel.querySelector('.scroll'))panel.querySelector('.scroll').scrollTop=saved.scroll;
  const p=saved.pose;
  v.jump([p.x,p.z],p.d,p.yaw,p.pitch);
}
function closePanel(){
  historyStack.length=0;select(null);bookmark='';showPlaces();
}
function openLink(l,origin){
  reverse=origin===l.b;select(l);v.frame(l.pts);
}
function centre(){
  if(!active){v.frame(v.geo.border);return;}
  if(active.type==='overpass'){
    const angle=along(active,active.length*.5)[2];
    v.jump(active.p,Math.max(114,active.length*1.72),active.id===60255961?.49:Math.PI-angle+.36,.49);return;
  }
  if(active.type==='crossing'){v.jump(active.p,65,.4,.69);return;}
  if(active.type==='table'){v.jump(active.p,Math.max(88,active.size*2.35),.9,.8);return;}
  if(v.path){v.frame(v.path.legs.flatMap(leg=>leg.l.pts));profile.track(false);return;}
  if(active.type==='link'){v.frame(active.pts);profile.track(false);return;}
  if(active.type==='tunnel'||active.type==='platform'||active.type==='rail'){
    v.frame(active.pts);
    panel.querySelectorAll('[data-portal]').forEach(b=>b.classList.remove('active'));
    return;
  }
  if(active.type==='station'){
    const spot=stops.find(q=>q[0]===active.id&&q[0]!=='3644');
    if(spot)v.jump(active.p,...spot.slice(3));else v.jump(active.p,410,.86,.61);
  }else if(active.type==='post')v.jump(active.p,490,.64,.65);
  else v.jump(active.p,123,.56,.47);
}
function inspect(item,callIndex){
  $('tip').hidden=true;$('results').hidden=true;$('find').value='';
  if(item?.type==='portal'){
    if(active!==item.tunnel)inspect(item.tunnel);
    portalView(item.tunnel,item.index);return;
  }
  if(!item||item===active)return;
  remember();
  const from=active?.type==='station'?active.id:null;
  bookmark=item.type==='station'?item.id:'';
  showPlaces();
  if(item.type==='link')openLink(item,from);
  else{
    tab=item.type==='station'&&item.board.length&&!item.board.some(q=>!q.terminal)?'arrivals':'departures';
    select(item,callIndex);
    if(item.type!=='rail'&&item.type!=='platform')centre();
  }
}
function hover(item,x,y){
  const tip=$('tip');
  if(!item||item===active){tip.hidden=true;return;}
  let title='',sub='';
  if(item.type==='station'){
    title=item.name;sub=item.board.length?item.board.length+' timetable calls':'Operating point';
  }else if(item.type==='signal'){
    title=signalTitle(item);sub='Mapped point · '+(item.form||'type unspecified');
  }else if(item.type==='post'){
    title=item.kind+' · '+chainage(item.chain);sub='Published distance · estimated location';
  }else if(item.type==='link'){
    title=place(item.a)+' – '+place(item.b);
    sub=[lineName(item),trackName(item),limitLabel(item.road)].join(' · ');
  }else if(item.type==='tunnel'||item.type==='portal'){
    const t=item.tunnel||item;
    title=t.title;
    sub=(t.record?t.record.length_m+' m · ':'')+(item.tunnel?'View portal':'Underground track');
  }else if(item.type==='table'){
    title=tableName(item);sub=item.connections.length+' mapped track ends';
  }else if(item.type==='overpass'){
    title=bridgeName(item);sub=roadKind(item)+' · way '+item.id;
  }else if(item.type==='crossing'){
    title='Level crossing';sub='OpenStreetMap · node '+item.id;
  }else if(item.type==='rail'||item.type==='platform'){
    title=railName(item);sub='Mapped '+(item.type==='rail'?'track':'platform')+' · '+item.id;
  }
  tip.innerHTML=esc(title)+'<span>'+esc(sub)+'</span>';
  tip.hidden=false;
  tip.style.left=clamp(x+13,5,innerWidth-tip.offsetWidth-8)+'px';
  tip.style.top=Math.max(6,y-tip.offsetHeight-13)+'px';
}

function message(text){
  $('status').textContent=text;$('status').hidden=false;
  clearTimeout(message.timer);
  message.timer=setTimeout(()=>$('status').hidden=true,3600);
}
function modal(title,content){
  const d=$('dialog');
  d.innerHTML=`<div class="row"><h2 id="modalTitle">${esc(title)}</h2>
  <button class="sq" aria-label="Close dialog" data-do="dismiss">${icon('close')}</button></div>${content}`;
  if(!d.open)d.showModal();
  d.scrollTop=0;
}
function layerMenu(){
  const controls=Object.entries(layers).map(([k,label])=>
    `<label class="layerRow"><span>${label}</span><input type="checkbox" data-layer="${k}" ${v.layers[k]?'checked':''}></label>`).join('');
  modal('Map layers',`<p>Zoom in for platforms, trackside equipment and buildings.</p>${controls}
    <p class="key"><i class="sig"></i> Mapped equipment <i class="post"></i> Published chainage</p>
    <p>At a distance, continuous lines follow matched railway geometry. Dashed lines use timetable fragments or straight connections.</p>`);
}
function credits(){
  const audit=net.data.audit;
  modal('Sources &amp; scale'.replace('&amp;','&'),`<p>${esc(dayText(net.data.day))} · ${esc(net.data.feed)}</p>
    <h3>Published timetable</h3><p>${fmt(audit.trains)} trips and ${fmt(audit.calls)} calls from MÁV GTFS. The map uses only trips with two or more timed calls. No minimum frequency applies.</p>
    <h3>Railway</h3><p>${fmt(net.data.mapped)} of ${fmt(audit.links)} links follow a mapped rail path. Each represents one possible route. The train timetable does not identify a particular platform or track.</p>
    <p>Speeds have a published match on ${fmt(audit.speed_links)} links. Sources include VPE 10B annex 2.3.1, the European register of infrastructure, and local operator publications. The lower figure is an estimate when values differ or the vehicle is unknown.</p>
    <p>${audit.block_spans.posts||0} spans use documented block layouts. Mapped signals are a separate layer. Values shown as 24+00 are chainages in hundred-metre units, here 2,400 m from the line origin. A documented distance alone gives no exact GPS position.</p>
    <h3>Surface &amp; grades</h3><p>The ground uses Mapzen elevation tiles, with vertical exaggeration in wide views. It includes trees and roofs. Only the coloured intervals below a profile show published signed rail gradients. Rust marks a climb and blue a descent.</p>
    <p>Streets, building outlines, railway paths and equipment come from the 1 January 2026 Hungary extract. The scenery simplifies buildings, heights, trees, platforms, wires, signals and a parked scale train.</p>
    <div class="refs">${source('© OpenStreetMap contributors · ODbL 1.0','https://www.openstreetmap.org/copyright')}
    ${source('Geofabrik · Hungary','https://download.geofabrik.de/europe/hungary.html')}
    ${source('Mapzen · elevation sources & credits','https://github.com/tilezen/joerd/blob/master/docs/attribution.md')}
    ${source('European Union Agency for Railways · RINF v12.0 · 6 Dec 2026 · EUPL-1.2','https://zenodo.org/records/24899606')}
    ${source('VPE · 2025/26 network statement','https://vpe.kti.hu/husz-archiv/archiv-husz-dokumentumok-2025-2026/')}</div>
    <p>European terrain uses Copernicus data and information funded by the European Union, EU-DEM layers. Austria © offene Daten Österreichs. SRTM and GMTED2010 courtesy of the U.S. Geological Survey. Surrounding terrain and map imagery are illustrative.</p>`);
}
function guide(){
  modal('Explore the railway',`<p>This is a static timetable atlas. The train shows scale. No traffic is running.</p>
    <h3>Explore the atlas</h3>
    ${listRow('demo','3639','Déli · station','Select a departure to see its calling pattern.')}
    ${listRow('tunnel','8074705','Déli · Kis-Gellért-hegyi alagút','Visit both ends of the double-track tunnel.')}
    ${listRow('overpass','60255961','Déli · Márvány utca','Look down the tracks under the road bridge.')}
    ${listRow('demo','signal','Déli → Kelenföld · signals','Inspect the 715 m and 942 m open-line blocks.')}
    ${listRow('demo','3644','Bicske · gradients','Use Track view and drag the distance cursor.')}
    ${listRow('table','246853701','Budapest · turntable','Follow the track ends around the pit.')}
    <button class="outline fill" data-do="tunnels">${icon('tunnel')}Browse railway tunnels</button>
    <h3>Camera</h3>
    <p>Drag to pan. Scroll or pinch to zoom. Right-drag or hold Shift while dragging to rotate and tilt. On a touch screen, twist with two fingers and use the tilt button.</p>
    <p>W A S D move, Q E rotate, R F tilt. Use / to find a train or station. Press Escape to return and H for a clear view.</p>
    <button class="primary fill" data-do="credits">Sources &amp; limitations</button>`);
}
function aboutTrain(){
  modal('Stationary scale train',`<p>This three-car model shows the size of the railway in 3D. Its shape, livery, position and length are illustrative. It represents no specific GTFS service or assigned platform.</p>
  <p>It appears at the selected station when there is a long enough mapped standard-gauge track nearby. The timetable is for browsing only.</p>
  <button class="primary fill" data-do="layers">Map layers</button>`);
}

function timeDialog(){
  modal('Timetable start',`<p>Scroll the board to a scheduled time. All times are local to Hungary.</p>
    <form id="timeForm"><input type="text" maxlength="5" pattern="[0-9]{1,2}:[0-5][0-9]" aria-label="Start time" required value="${time(clock)}">
      <button class="primary" type="submit">Show calls</button></form>
      <p>Times after 24:00 continue the same service day.</p>`);
  $('timeForm').onsubmit=e=>{
    e.preventDefault();clock=readClock(e.target.querySelector('input').value);$('dialog').close();select(active);
  };
}
function dateDialog(){
  if(offline){
    modal('Timetable edition',`<p>This portable copy contains ${esc(dayText(net.data.day))}, with ${fmt(net.data.audit.trains)} trips. The local server can open other days in the MÁV timetable.</p><button class="primary" data-do="credits">Sources &amp; scale</button>`);
    return;
  }
  modal('Service day',`<p>Display another day of the saved MÁV timetable. Infrastructure is a historical snapshot.</p>
    <form id="dayForm"><input type="date" aria-label="Service day" required value="${net.data.day}" min="${dateRange[0]}" max="${dateRange[1]}">
    <button class="primary" type="submit">Load day</button></form><p id="dayMessage" role="status"></p>`);
  const form=$('dayForm'),dialog=$('dialog');
  form.onsubmit=async e=>{
    e.preventDefault();
    const day=form.querySelector('input').value;
    form.querySelector('button').disabled=true;
    const message=$('dayMessage');message.textContent='Reading timetable…';
    try{
      const data=await schedule(day);
      if(!form.isConnected||!dialog.open)return;
      const last=active?.type==='station'?active.id:'';
      net=network(data);v.net=net;
      lastQuery=null;
      historyStack.length=0;bookmark='';
      $('date').textContent=dayText(data.day);
      tab='departures';
      select(net.stations.get(last)||null);
      showPlaces();v.invalidate();dialog.close();
    }catch(error){message.textContent=error.message;form.querySelector('button').disabled=false;}
  };
}
function search(){
  const term=clean($('find').value.trim());
  const menu=$('results');
  menu.hidden=false;
  const byName=term?net.places.filter(q=>clean(q.name).includes(term)||term===q.id):net.places.slice(0,6);
  if(term)byName.sort((a,b)=>+clean(b.name).startsWith(term)-+clean(a.name).startsWith(term));
  const services=term?net.trips.filter(t=>clean(t.name).includes(term)||t.id===term).slice(0,15):[];
  const tunnels=term?v.geo.tunnels.all.filter(t=>t.record||t.name).filter(t=>
    clean(tunnelTitle(t)+' '+t.title+' tunnel alagút').includes(term)).slice(0,7):[];
  const tables=term?v.geo.tables.all.filter(t=>String(t.id)===term||clean(tableName(t)+' '+(t.kind==='turntable'?'fordítókorong':'tolópad')).includes(term))
    .sort((a,b)=>delta(a.p,[v.pose.x,v.pose.z])-delta(b.p,[v.pose.x,v.pose.z])):[];
  const bridges=term.length>=3?[...v.geo.overpasses.values()].filter(t=>String(t.id)===term||clean(bridgeName(t)+' '+roadKind(t)+' felüljáró').includes(term))
    .sort((a,b)=>delta(a.p,[v.pose.x,v.pose.z])-delta(b.p,[v.pose.x,v.pose.z])).slice(0,20):[];
  const row=(t,key,label,note)=>`<button data-${key}="${esc(t.id)}">${icon(key==='trip'?'train':'station')}<span>${esc(label)}<small>${esc(note)}</small></span></button>`;
  menu.innerHTML=byName.slice(0,services.length?6:14).map(s=>row(s,'station',s.name,s.board.length?s.board.length+' calls':'Operating point')).join('')+
    tunnels.map(t=>row(t,'tunnel',tunnelTitle(t),'Tunnel · '+(t.record?t.record.length_m+' m':'Mapped'))).join('')+
    tables.map(t=>row(t,'table',tableName(t)+' · '+t.id,t.connections.length+' mapped track ends · '+km(delta(t.p,[v.pose.x,v.pose.z]))+' away')).join('')+
    bridges.map(t=>row(t,'overpass',bridgeName(t),roadKind(t)+' · '+km(delta(t.p,[v.pose.x,v.pose.z]))+' away')).join('')+
    services.map(t=>row(t,'trip',t.name,time(t.calls[0][2])+' · '+place(t.calls[0][0])+' → '+place(t.calls.at(-1)[0]))).join('')||
    '<p class="pad">No match for this service day.</p>';
}
function action(key){
  const p=v.pose,d=$('dialog');
  if(key!=='dismiss'&&d.open)d.close();
  switch(key){
    case 'dismiss':d.close();break;
    case 'close':closePanel();break;
    case 'back':back();break;
    case 'plus':v.zoom(.62);break;
    case 'minus':v.zoom(1.63);break;
    case 'pitch':v.jump([p.x,p.z],p.d,p.yaw,p.pitch>1.3?.54:p.pitch<.75?1.06:1.55);break;
    case 'layers':layerMenu();break;
    case 'journey':findJourney();break;
    case 'whole':inspect(net.data.trains[active.id],active.range[0]);break;
    case 'tunnels':tunnelList();break;
    case 'centre':centre();break;
    case 'model':aboutTrain();break;
    case 'credits':credits();break;
    case 'time':timeDialog();break;
    case 'reverse':{
      const m=active.metres-profile.m,follow=profile.follow;
      reverse=!reverse;select(active);profile.move(m,false);
      if(follow)profile.track(true);
      break;
    }
    case 'closeup':v.jump(active.p,51,((active.bearing||0)+60)*Math.PI/180,.32);break;
    case 'along':profile.track();break;
  }
}
function bindUI(){
  $('dateBtn').onclick=dateDialog;
  $('direct').onclick=findJourney;
  $('guide').onclick=guide;
  $('compass').onclick=()=>v.jump([v.pose.x,v.pose.z],v.pose.d,0,v.pose.pitch);
  $('fullscreen').onclick=async()=>{
    try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen();}
    catch{message('Use the browser full-screen shortcut.');}
  };
  $('find').onfocus=$('find').oninput=search;
  $('find').onkeydown=e=>{
    if(e.key==='Enter'||e.key==='ArrowDown'){
      const b=$('results').querySelector('button');e.preventDefault();
      if(e.key==='Enter'){b?.click();$('find').blur();}else b?.focus();
    }
  };
  $('dialog').onclick=e=>{if(e.target===$('dialog'))$('dialog').close();};
  $('dialog').onchange=e=>{
    if(e.target.dataset.layer)v.setLayer(e.target.dataset.layer,e.target.checked);
  };
  document.addEventListener('pointerdown',e=>{
    if(!e.target.closest('#finder'))$('results').hidden=true;
    $('tip').hidden=true;
  });
  document.addEventListener('click',e=>{
    const button=e.target.closest('button');
    if(!button)return;
    const data=button.dataset;
    if(data.do)action(data.do);
    else if(data.tab){tab=data.tab;select(active);}
    else if(data.station)inspect(net.stations.get(data.station));
    else if(data.overpass){
      if($('dialog').open)$('dialog').close();
      if(!v.layers.crossings)v.setLayer('crossings',true);
      inspect(v.geo.overpasses.get(+data.overpass));
    }
    else if(data.table){
      if($('dialog').open)$('dialog').close();
      inspect(v.geo.byTable.get(+data.table));
    }
    else if(data.end){
      const end=active.ends.find(e=>e.node===+data.end);
      v.jump(end.p,72,v.pose.yaw,.66);
    }
    else if(data.rail)inspect(v.geo.ways.get(+data.rail));
    else if(data.tunnel){
      if($('dialog').open)$('dialog').close();
      const t=tunnelById(data.tunnel);
      if(!t)return;
      inspect(t);
      if(t.portals.length)portalView(t,0);
    }
    else if(data.portal!=null)portalView(active,Number(data.portal));
    else if(data.link)inspect(net.edges.get(data.link));
    else if(data.signal)inspect(v.geo.signals.all.find(s=>s.id===+data.signal));
    else if(data.post)inspect(net.posts.all[+data.post]);
    else if(data.trip)inspect(net.data.trains[data.trip],Number(data.call));
    else if(data.distance!=null)profile.move(Number(data.distance),true,true);
    else if(data.demo){
      $('dialog').close();
      if(data.demo==='signal'){
        const l=net.edges.get(pair('3639','3640'));
        if(l){remember();openLink(l,'3639');}else message('This connection has no service today.');
      }else gotoSpot(data.demo);
    }
  });
  document.addEventListener('keydown',e=>{
    if($('dialog').open||e.altKey||e.ctrlKey||e.metaKey)return;
    if(e.key==='Escape'){
      if(!$('results').hidden){$('results').hidden=true;$('find').blur();}
      else if(document.body.classList.contains('clear')){document.body.classList.remove('clear');v.layout();}
      else back();
    }
    if(e.target.closest('input,select'))return;
    if(profile.path&&(e.key==='['||e.key===']'))profile.step(e.key===']'?1:-1);
    if(e.key==='/'){e.preventDefault();$('find').focus();}
    if(e.key==='?')guide();
    if(e.key.toLowerCase()==='h'){document.body.classList.toggle('clear');v.layout();}
    if(e.key==='+'||e.key==='=')action('plus');
    if(e.key==='-')action('minus');
  });
}

async function start(){
  symbols();
  const day=new URLSearchParams(location.search).get('day');
  const [geo,data]=await Promise.all([geography(),schedule(day)]);
  net=network(data);$('date').textContent=dayText(data.day);
  $('caption').textContent='Building the station view…';
  v=new MapView($('scene'),$('overlay'),geo,net);
  v.onframe=frame;profile=new Profile(v,$('section'));
  v.onpick=inspect;
  profile.inspect=(item,leg,m)=>{
    if(item.type!=='link'){inspect(item);return;}
    if(item!==active){
      remember();openLink(item,leg.rev?item.b:item.a);
      profile.move(m-leg.start,false);
    }else{
      panel.querySelector('.scroll')?.scrollTo({top:0,behavior:'smooth'});
    }
  };
  profile.onmove=(at,focus)=>{
    const list=panel.querySelector('.tripList');if(!list)return;
    const old=list.querySelector('.chosen');
    const chosen=at!=null?list.querySelector('[data-distance="'+at+'"]'):null;
    if(chosen===old)return;
    old?.classList.remove('chosen');chosen?.classList.add('chosen');
    if(chosen&&focus&&innerWidth>=765)list.scrollTop=chosen.offsetTop-list.offsetTop-list.clientHeight*.35;
  };
  v.onhover=hover;
  bindUI();
  $('places').onclick=e=>{const b=e.target.closest('button');if(b)gotoSpot(b.dataset.spot)};
  gotoSpot(net.stations.has('3639')?'3639':'hu',false);
  v.draw();
  await document.fonts.ready;
  v.invalidate();
  $('loading').hidden=true;
}
start().catch(e=>{
  console.error(e);
  $('progress').hidden=true;
  $('caption').textContent=e.message+' · Open the atlas in Edge or Chrome with hardware acceleration enabled.';
});
