// Every link appears here. Map marker clustering is purely a display choice.
let sectionList=[], edgePage=0;
const geometryName=l=>l.evidence==='osm'?'OpenStreetMap':l.evidence==='shape'?'GTFS fragment':'Straight line';
const distanceName=l=>l.tariff?'VPE tariff distance':l.raw==='shape'?'GTFS shape estimate':'Straight-line estimate';
const pointLabel=k=>({meet:'Meeting point',no_meet:'No crossing',halt:'Passenger halt',unknown:'Unclassified'})[data.stops[k][3]];
const capacity=l=>data.settings.tracks==='network'?l.tracks:data.settings.tracks==='single'?1:2;
function trackEvidence(l) {
  if (l.documented) return `${l.documented} ${l.documented===1?'track':'tracks'} · ${l.trackSource}`;
  return ({trunk:'Main line assumption',overlap:'Opposing timetable overlaps',assumed:'Single track assumed'})[l.basis];
}
function indexSections() {
  sectionList=Array.from(atlas.edges.values());
  sectionList.forEach((l,id)=>Object.assign(l,{id,rides:[],wait:0}));
  indexSpans();
  for (const t of trains) {
    for(let i=0;i<t.calls.length-1;i++) {
      const l=atlas.edges.get(keyFor(t.calls[i][0],t.calls[i+1][0]));
      const e=t.events[i];
      l.rides.push({t,i,start:e.departure,end:t.events[i+1].arrival});
      l.wait+=(e.wait||0)+(e.approach||0);
    }
  }
  for(const l of sectionList) {
    l.rides.sort((a,b)=>a.start-b.start);
    l.name=stopName(l.a)+' – '+stopName(l.b);
    l.search=clean(l.name+' '+l.span.nodes.map(stopName).join(' ')+' line '+l.line+' '+Array.from(new Set(l.rides.map(r=>r.t.name))).join(' '));
  }
}
function coverageDialog() {
  const a=data.audit;
  const quiet=sectionList.filter(l=>l.rides.length<10).length;
  modal('Service coverage',`<p class="eyebrow">${shortDate(data.day)} · ${esc(data.feed)}</p>
    <h3>${number(a.trains)} train trips · ${number(a.links)} links</h3>
    <p>Every rail trip with two or more timed calls is present. ${quiet} links have fewer than ten daily movements. No minimum frequency applies.</p>
    <p>${number(a.calls)} published calls and ${number(a.passes)} estimated passes. Links represent travel between adjacent model points. One physical railway may contain many links.</p>
    <h3>Station evidence</h3>
    <p>Of ${number(a.stations)} locations, ${number(a.meeting.meet||0)} match meeting points, ${number((a.meeting.halt||0)+(a.meeting.no_meet||0))} match halts or non-meeting points and ${a.meeting.unknown||0} remain unclassified.</p>
    <p>${a.extra_points} additional operating points mark junctions and places where trains can meet. Their map positions and passing times are approximate. ${a.through_halts} intermediate stops are inside shared reservations.</p>
    <h3>Tracks</h3>
    <p>${number(a.capacity.register||0)} of ${number(a.links)} links have a published track count. Other links use the line diagram or timetable, then a single-track assumption. Three-track approaches use one path in each direction.</p>
    <h3>Fixed blocks</h3>
    <p>Of ${data.spans.length} spans, ${a.block_spans.posts||0} use MÁV signal tables, ${a.block_spans.station||0} use station spacing and ${a.block_spans.estimate||0} use estimated intervals in the network layout. A span may include several halts.</p>
    <p>Both station limits are documented on ${a.limited_spans} spans. ${a.mirrored_spans} spans mirror a one-way record. In ${a.documented_directions} of ${number(2*data.spans.length)} directions, every boundary has a published chainage. Map positions are approximate.</p>
    <h3>Route profile</h3>
    <p>${number(a.speed_links)} links have a published maximum. ${number(a.rinf_links)} match the European register. ${number(a.line_speed_links)} have a national or local source. Those counts overlap.</p>
    <p>${number(a.bend_links)} links have estimated bends and ${number(a.grade_links)} include published grades covering ${(a.grade_metres/1000).toFixed(1)} km. Surface elevations on ${number(a.relief_links)} links are for display only.</p>
    <p class="note">Select a section to see the active layout, direction, source and individual movements. Map ticks are approximate positions along the model path.</p>
    <h3>Distance and route</h3>
    <p>${a.tariff_links} distances use VPE tariff kilometres. The rest use GTFS shape fragments or straight lines. Distances and map geometry are separate estimates.</p>
    <p>Map paths for ${number(data.mapped)} links follow OpenStreetMap rail geometry. Other links use the timetable feed or a straight line. The drawing has no effect on travel times.</p>
    <h3>Outside the simulation</h3><p>${a.excluded.non_rail||0} non-rail trips and ${a.excluded.fewer_than_two_calls||0} rail trips with no usable leg.</p>
    <p class="note">${Object.entries(a.one_call).map(([k,v])=>esc(k)+' ('+v+')').join(' · ')}</p>
    <p class="note">Only the chosen service day is represented. Freight, empty stock and routes absent from the feed cannot be inferred reliably.</p>`);
}
function sectionsPage() {
  const term=clean($('edgeFilter').value), mode=$('edgeType').value;
  const source=$('blockBasis').value;
  const list=sectionList.filter(l=>l.search.includes(term) && (mode==='all'||capacity(l)===+mode) && (source==='all'||l.span.basis===source));
  const order=$('edgeOrder').value;
  const value=l=>order==='quiet'?l.rides.length:order==='busy'?-l.rides.length:order==='wait'?-l.wait:order==='short'?l.span.shortest:-l.length;
  list.sort((a,b)=>value(a)-value(b)||a.name.localeCompare(b.name,'hu'));
  $('edgeCount').textContent=number(list.length)+' of '+number(sectionList.length)+' links';
  const pages=Math.max(1,Math.ceil(list.length/30));
  edgePage=Math.min(edgePage,pages-1);
  $('edgeRows').innerHTML=list.slice(edgePage*30,edgePage*30+30).map(l=>`<tr data-action="edge" data-index="${l.id}">
    <td><button class="text">${esc(l.name)}</button></td><td class="mono">${l.rides.length}</td>
    <td title="${esc(trackEvidence(l))}">${capacity(l)===1?'Single track':'Separate directions'}${l.documented?'':' · est.'}</td>
    <td title="${esc(l.tariff||distanceName(l))}">${(l.length/1000).toFixed(2)} km</td>
    <td><button class="text blockLink" data-action="blocks" data-index="${l.span.id}" title="Inspect whole span · shortest block ${number(l.span.shortest)} m">${blockNames[l.span.basis]} ${icon('right')}</button></td>
    <td>${geometryName(l)}</td><td>${mins(l.wait)}</td><td>${icon('right')}</td></tr>`).join('')||'<tr><td colspan="8">No matching sections.</td></tr>';
  $('edgePages').innerHTML=`<button class="outline" data-action="edgepage" data-index="${edgePage-1}" ${!edgePage?'disabled':''}>Previous</button>
    <span>${edgePage+1} / ${pages}</span>
    <button class="outline" data-action="edgepage" data-index="${edgePage+1}" ${edgePage>=pages-1?'disabled':''}>Next</button>`;
}
for (const k of ['edgeFilter','edgeOrder','edgeType','blockBasis']) $(k).oninput=()=>{edgePage=0;sectionsPage();};
function zoomSection() {
  atlas.fitLinks(atlas.layer==='blocks'?section.span.links:[section]);
}
function selectSection(l,zoom) {
  section=l;selected=station=null;pause();
  const first=l.rides.find(r=>r.end>now)||l.rides[0];
  if (zoom) now=(first.start+first.end)/2;
  if (page!=='network') location.hash='network';
  else tick(true);
  if (zoom) requestAnimationFrame(()=>{if(section===l)zoomSection();});
}
function speedInfo(l) {
  const r=l.road||{};
  const sources=[
    r.rinf_speed && `<h3>Section · ${r.rinf_speed} km/h</h3><p>ERA RINF · ${esc(r.reference)} · ${r.era_record==='24899606'?'6 Dec 2026':r.era_record==='20012690'?'3 May 2026':'edition unknown'}</p>`,
    r.line_speed && `<h3>Line · ${r.line_speed} km/h${r.motor_speed?' locomotive · '+r.motor_speed+' km/h motor coach':''}</h3><p>${esc(r.speed_source)}</p>`
  ].filter(Boolean);
  modal('Published speeds',`<p>${esc(l.name)}</p>${sources.join('')}
    <h3>${r.speed?'Route profile · '+r.speed+' km/h':'No matching speed record'}</h3>
    <p>${r.speed?'These are maxima for an infrastructure section. Lower local limits can apply. Where values differ, the lower one is an estimate. GTFS does not supply the train formation.':'The route profile uses the assumed train class maximum.'}</p>
    <p class="note">${data.settings.running==='profile'?'The profile estimates timing at intermediate points and limits recovery.':'Timetable mode uses the published clock.'} GTFS times can conflict with the calculated minimum.</p>`);
}
let sectionKey='';
function showSection(full) {
  const l=section, key=l.id+'-'+Math.floor(now/60);
  if (!full && key===sectionKey) return;
  sectionKey=key;
  const capacityText=(data.settings.tracks!=='network'?'Global override · ':'')+esc(trackEvidence(l));
  const reservation=capacity(l)===1 && l.section ?
    (l.following?'Directional lock with following trains':'One train per shared section') :
    (capacity(l)===1?'Opposing traffic must clear the link':'Separate directions');
  const current=l.rides.findIndex(r=>r.end>now);
  const items=l.rides.map(({t,i,start,end},j)=>`<button data-ride="${j}" class="${j===current?'nextRide':''}">
    <time>${time(start)}</time>${badge(t)}<span>${esc(stopName(t.calls[i+1][0]))}</span><small>${Math.ceil((end-start)/60)} min</small>${icon('right')}</button>`).join('');
  const panel=$('inspector');
  const previous=panel.querySelector('.scroll')?.scrollTop||0;
  panel.innerHTML=`<div class="pad">
      <div class="spread"><p class="eyebrow">${l.line?'Line '+esc(l.line):'Rail section'} · ${(l.length/1000).toFixed(2)} km est.</p>
        <button class="square" data-action="clear" aria-label="Close section">${icon('close')}</button></div>
      <h2>${esc(l.name)}</h2>
      <p class="note" title="${esc(l.tariff)}">${esc(pointLabel(l.a))} · ${esc(pointLabel(l.b))}<br>${distanceName(l)} · ${geometryName(l)}<br>
        <button class="text" data-action="speeds">${l.road?.speed?'Profile ceiling · '+l.road.speed+' km/h'+(l.road.motor_speed||(l.road.rinf_speed&&l.road.line_speed&&l.road.rinf_speed!==l.road.line_speed)?' est.':''):'Class speed assumed'} ${icon('right')}</button></p>
      <div class="routeSummary"><div><p class="eyebrow">Movements</p><strong>${l.rides.length}</strong></div>
        <div><p class="eyebrow">Waiting</p><strong>${mins(l.wait)}</strong></div></div>
      ${miniBlocks(l.span)}
      <div class="actions"><button class="accent" data-action="edgeclose">${icon('restrict')}Restrict line</button>
        <button class="outline" data-action="edgezoom">${icon('fit')}Zoom in</button></div></div>
    <div class="subhead">Entry time · service · direction <time>${time(now)}</time></div>
    <div class="menu scroll">${items}</div>
    <div class="bottomLink"><span>${capacityText}<br>${reservation}</span>
      <button class="text" data-action="coverage">Coverage</button></div>`;
  const scroller=panel.querySelector('.scroll');
  const next=panel.querySelector('.nextRide');
  if (full && next) scroller.scrollTop=Math.max(0,next.getBoundingClientRect().top-scroller.getBoundingClientRect().top-50);
  else scroller.scrollTop=previous;
  scroller.onclick=e=>{
    const button=e.target.closest('[data-ride]');if(!button)return;
    const r=l.rides[+button.dataset.ride];now=(r.start+r.end)/2;
    selectTrain(r.t.id);
  };
}
