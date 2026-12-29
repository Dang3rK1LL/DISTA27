// The same selected trip is shared by the map, service board and comparison.
function rowButton(t,detail) {
  return `<button data-train="${esc(t.id)}">${badge(t)}<span>${esc(dest(t))}</span><small>${detail}</small>${icon('right')}</button>`;
}
let inspectorKey='';
function renderInspector(full) {
  const panel=$('inspector');
  const ride=selected && position(selected);
  const key=[selected?.id,station,ride?.i,ride?.part===0,showPass,Math.floor(now/60)].join('|');
  if (!full && key===inspectorKey) return;
  const previous=panel.querySelector('.scroll')?.scrollTop||0;
  inspectorKey=key;
  if (!selected) {
    const calls=[];
    const operating=station?.startsWith('vpe-');
    if (station) {
      for (const t of trains) t.calls.forEach(([k,,,pub],i)=>{
        if (k===station && (pub||operating) && i<t.calls.length-1)
          calls.push({t,at:t.events[i].departure,delay:t.events[i].departure-t.calls[i][2]});
      });
      calls.sort((a,b)=>a.at-b.at);
    }
    const items=station ? calls.filter(r=>r.at>=now).slice(0,40) :
      active.map(a=>({t:a.t,delay:a.late})).slice(0,60);
    panel.innerHTML=`<div class="pad">
      <div class="spread"><p class="eyebrow">${operating?'Operating point':station?'Station board':'Network overview'}</p>
      ${station?'<button class="square" data-action="clear" aria-label="Close station">'+icon('close')+'</button>':''}</div>
      <h2>${station?esc(stopName(station)):'Hungary'}</h2>
      ${operating?'<p class="note">Estimated position and passing times · '+esc(data.stops[station][4])+'</p>':''}
      <div class="routeSummary"><div><p class="eyebrow">${operating?'Passes':station?'Departures':'Trains'}</p>
      <strong>${number(station?calls.length:trains.length)}</strong></div>
      <div><p class="eyebrow">${station?'Remaining':'Locations'}</p>
      <strong>${number(station?calls.filter(x=>x.at>=now).length:stopList.length)}</strong></div></div>
      <div class="actions">${station?'<button class="outline" data-action="focus">Zoom to station</button>':''}
      <button class="accent" data-action="board">Browse services ${icon('right')}</button></div></div>
      <div class="subhead">${operating?'Upcoming passes':station?'Upcoming departures':'Active trains · largest delay first'}<time>${time(now)}</time></div>
      <div class="menu scroll">${items.map(({t,at,delay})=>rowButton(t,
        (station?time(at)+' · ':'')+(delay>0?mins(delay,true):'On time'))).join('') || '<p class="pad">No more services at this time.</p>'}</div>`;
  } else {
    const t=selected, delay=terminal(t), end=t.calls.length-1;
    const pos=ride?ride.i:now<t.calls[0][2]?-1:end;
    const items=t.calls.map(([k,a,d,pub],i)=>{
      if (!pub && !showPass) return '';
      const e=t.events[i], at=i===end?e.arrival:e.departure, scheduled=i===end?a:d;
      const diff=at-scheduled;
      const cause=e.primary?'Added '+mins(e.primary):e.background?'Starting delay · '+mins(e.background):e.stop_loss?'Extra stop · '+mins(e.stop_loss):e.incident?'Extra run · '+mins(e.incident):e.wait?e.cause+' · '+mins(e.wait):e.approach?'Approach · '+mins(e.approach):e.speed_loss?'Speed limit':!pub?'Pass':'';
      const current=i===pos && (!ride || !ride.part);
      return `<button class="stop ${i<=pos?'past':''} ${current?'current':''} ${pub?'':'pass'}" data-action="event" data-index="${i}">
        <span class="node"></span><span class="name">${esc(stopName(k))}${cause?'<small>'+esc(cause)+'</small>':''}</span>
        <span>${diff>0?'<time class="was">'+time(scheduled)+'</time>':''}<time>${time(at)}</time></span>
        <span class="difference ${diff>60?'late':'muted'}">${diff?'+'+(diff<60?'<1':Math.round(diff/60)):'·'}</span>
      </button>`;
    }).join('');
    const state=ride ? (ride.part===0?'At ':'Next · ')+stopName(t.calls[pos+(ride.part===0?0:1)][0])
      : pos<0?'Scheduled':'Arrived';
    const extra=t.name.split(' ').slice(1).join(' ');
    panel.innerHTML=`<div class="pad">
      <div class="spread"><div class="eyebrow">${esc(t.operator)} · ${t.profile}</div>
      <button class="square" data-action="clear" title="Network overview" aria-label="Close train">${icon('close')}</button></div>
      <div class="titleLine">${badge(t)}<h2>${esc(dest(t))}</h2></div>
      <div class="muted">From ${esc(origin(t))}${extra?' · '+esc(extra):''}</div>
      <div class="routeSummary">
        <div><p class="eyebrow">Departure</p><strong>${time(t.events[0].departure)}</strong></div>
        <div><p class="eyebrow">Arrival</p><strong>${time(t.events.at(-1).arrival)}</strong>
        <span class="status ${delay>60?'late':''}">${delay?mins(delay,true):'On time'}</span></div>
      </div>
      <div class="actions"><button class="accent" data-action="delay">${icon('clock')}Add delay</button>
      <button class="outline" data-action="restrict">${icon('restrict')}Restrict line</button></div>
    </div>
    <div class="subhead"><span>${esc(state)}</span><label><input id="pass" type="checkbox" ${showPass?'checked':''}> Passes</label></div>
    <div class="scroll stops">${items}</div>
    <div class="bottomLink"><span>${t.calls.filter(c=>c[3]).length} stops · ${Math.round(tripKm(t))} km est.</span>
      <button data-action="trace" class="text">Delay trace ${icon('right')}</button></div>`;
    $('pass').onchange=e=>{showPass=e.target.checked;renderInspector(true);};
  }
  const scroller=panel.querySelector('.scroll');
  if (scroller) {
    if (!full) scroller.scrollTop=previous;
    else if (ride) {
      const row=scroller.querySelector('.current')||scroller.querySelector('.stop:not(.past)');
      if (row) scroller.scrollTop=Math.max(0,row.getBoundingClientRect().top-scroller.getBoundingClientRect().top-105);
    }
  }
}
function tripKm(t) {
  return t.calls.slice(1).reduce((sum,c,i)=>sum+atlas.edges.get(keyFor(t.calls[i][0],c[0])).length/1000,0);
}

function services() {
  const term=clean($('filter').value);
  let rows=trains.filter(t=>t.query.includes(term));
  const mode=$('which').value;
  if (mode==='late') rows=rows.filter(t=>terminal(t)>300);
  if (mode==='changed') rows=rows.filter(t=>delta(t)>30);
  if (mode==='running') rows=rows.filter(position);
  if ($('order').value==='late') rows.sort((a,b)=>terminal(b)-terminal(a));
  if ($('order').value==='change') rows.sort((a,b)=>delta(b)-delta(a));
  $('total').textContent=number(rows.length)+' services';
  const pages=Math.max(1,Math.ceil(rows.length/30));
  servicePage=Math.min(servicePage,pages-1);
  $('rows').innerHTML=rows.slice(servicePage*30,servicePage*30+30).map(t=>`<tr data-train="${esc(t.id)}">
    <td><button class="text" title="${esc(t.id)}">${badge(t)} ${esc(t.name.split(' ').slice(1).join(' '))}</button></td>
    <td>${esc(origin(t))}</td><td>${esc(dest(t))}</td><td><time>${time(t.events[0].departure)}</time></td>
    <td><time>${time(t.events.at(-1).arrival)}</time></td>
    <td class="${terminal(t)>300?'late':''}">${terminal(t)?mins(terminal(t),true):'On time'}</td>
    <td class="${delayClass(delta(t))}">${delta(t)?mins(delta(t),true):'–'}</td><td>${icon('right')}</td></tr>`).join('')
    ||'<tr><td colspan="8">No matching trains. Try another station or filter.</td></tr>';
  $('pagination').innerHTML=`<button class="outline" data-action="prev" ${!servicePage?'disabled':''}>Previous</button>
    <span>${servicePage+1} / ${pages}</span>
    <button class="outline" data-action="next" ${servicePage>=pages-1?'disabled':''}>Next</button>`;
}
for (const k of ['filter','which','order']) $(k).oninput=()=>{servicePage=0;services();};

function comparison() {
  const fixed=data.settings.signal==='fixed'?data.metrics:data.other;
  const moving=fixed===data.metrics?data.other:data.metrics;
  const difference=fixed.net_s-moving.net_s;
  const affected=trains.filter(t=>delta(t)!==0).sort((a,b)=>Math.abs(delta(b))-Math.abs(delta(a)));
  const block=(title,field)=>{
    const max=Math.max(1,Math.abs(fixed[field]),Math.abs(moving[field]));
    return `<div class="plot"><p class="eyebrow">${title}</p>${[fixed,moving].map((m,i)=>
      `<div class="spread"><span>${i?'Moving':'Fixed'} block</span><span class="mono">${mins(m[field])}</span></div>
      <div class="track ${i?'alt':''}"><div style="width:${Math.abs(m[field])/max*100}%"></div></div>`).join('')}</div>`;
  };
  const measure=(title,k,format=mins)=>`<tr><td>${title}</td><td>${format(fixed[k])}</td><td>${format(moving[k])}</td></tr>`;
  $('compare').innerHTML=`<div class="pageTop">
    <div><p class="eyebrow">${shortDate(data.day)} · ${number(trains.length)} services</p><h1>Signalling comparison</h1></div>
    <div class="actions"><button class="outline" data-action="scenario">${icon('switch')}Scenario</button>
    <button class="primary" data-action="export">${icon('download')}Export</button></div></div>
    <div class="grid">
      <div class="panel"><h2>Impact of the scenario</h2>
        <p class="note">Each result subtracts a control with the same signalling and background delays. Minutes are summed across train arrivals at their final stop.</p>
        <div class="big">${mins(difference,true)}</div><p class="muted">Fixed minus moving · net change</p>
        ${block('Net change in terminal delay','net_s')}
        <p class="note">${fixed.net_s<0||moving.net_s<0?'Bar lengths show magnitudes. Negative values mean less delay than the control. ':''}One simulated day with the same interventions. These are model outputs, not observed performance.</p>
      </div>
      <div class="panel">
        <h2>Delay accounting</h2>
        <div class="scroll"><table><thead><tr><th>Measure</th><th>Fixed</th><th>Moving</th></tr></thead><tbody>
          ${measure('Control','baseline_s')+measure('With scenario','terminal_s')+measure('Added','added_s')+measure('Saved','saved_s')+
             measure('Net change','net_s')+measure('Affected trains','affected',number)+measure('Over 5 min late','late_5m',number)}
        </tbody></table></div>
        <p class="note">Affected counts final arrivals more than 30 seconds later than the control. A different train order can also save time.</p>
      </div>
      <div class="panel"><h2>Changed arrivals</h2><p class="note">${data.settings.signal==='fixed'?'Fixed':'Moving'} block · ${number(affected.length)} services with a non-zero change. Select one to inspect its journey.</p>
        <div class="menu">${affected.slice(0,12).map(t=>rowButton(t,time(t.calls[0][2])+' · '+mins(delta(t),true))).join('')||'<button data-action="board">Choose a train and add a delay →</button>'}</div>
      </div>
      <div class="panel"><h2>Model inputs</h2>
        <p>${number(data.audit.calls)} timetable calls · ${number(data.audit.passes)} inferred passes</p>
        <p>${number(data.audit.tariff_links)} of ${number(data.audit.links)} lengths use VPE tariff kilometres</p>
        <p>${data.settings.block_m} m target block · ${data.settings.floor_s} s minimum gap</p>
        <p>${data.settings.recovery_pct}% running recovery · ${data.settings.dwell_pct}% dwell recovery</p>
        <p>Background delays · ${data.settings.traffic==='sample'?'April sample, seed '+data.settings.traffic_seed:'Off'}</p>
        <p class="note">Feed ${esc(data.feed)} · DISTA27 v${esc(data.model)}. Infrastructure assumptions and timetable rounding can create delays before an intervention.</p>
        <button class="text" data-action="settings">Change assumptions ${icon('right')}</button>
      </div>
    </div>`;
}
