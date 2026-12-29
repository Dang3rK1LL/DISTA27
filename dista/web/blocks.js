// A span can cross several passenger halts. Its two directional sets of
// offsets come from the same layout that dispatch uses in Python.
const blockNames={posts:'MÁV layout',station:'Station spacing',estimate:'Estimated',uniform:'Uniform grid',custom:'Edited'};
const blockColors={posts:'#222628',station:'#996322',estimate:'#a6aaac',uniform:'#676d70',custom:'#df5726'};
const blockSizes=bounds=>bounds.slice(1).map((v,j)=>v-bounds[j]);
const spanEnds=s=>keyFor(s.nodes[0],s.nodes.at(-1));
const editedIndex=s=>data.scenario.layouts.findIndex(r=>keyFor(r.a,r.b)===spanEnds(s));
function indexSpans() {
  data.spans.forEach((s,id)=>{
    s.id=id;
    s.length=s.distances.at(-1);
    s.shortest=Math.min(...blockSizes(s.forward),...blockSizes(s.reverse));
    s.links=s.nodes.slice(1).map((b,j)=>{
      const a=s.nodes[j],l=atlas.edges.get(keyFor(a,b));
      l.span=s;l.leading=a;
      return l;
    });
  });
}
function blockBar(s,bounds,occupied=[],compact=false) {
  function bar(m,cls,label='') {
    if(!m)return '';
    const text=!compact && m/s.length>.085?label:'';
    return `<span class="${cls}" style="width:${m/s.length*100}%" title="${number(m)} m">${text}</span>`;
  }
  return `<div class="blockBar ${compact?'mini':''}" aria-hidden="true">
    ${bar(bounds[0],'margin')}
    ${blockSizes(bounds).map((m,i)=>bar(m,occupied[i]?'inside':'open',pad(i+1))).join('')}
    ${bar(s.length-bounds.at(-1),'margin')}</div>`;
}
function miniBlocks(s) {
  return `<button class="blockPreview" data-action="blocks" data-index="${s.id}">
    <span class="spread">Inspect blocks <small>${blockNames[s.basis]} ${icon('right')}</small></span>
    ${blockBar(s,s.forward,[],true)}
  </button>`;
}
function signalDetails(e,i) {
  if(!e.entry_block_s && !e.signal_holds?.length)return '';
  return `<div class="postNote">
    ${e.entry_block_s?`<span>${mins(e.entry_block_s)} of the departure hold was for block clearance.</span>`:''}
    ${(e.signal_holds||[]).map(([m,a,b])=>`<button class="text" data-action="postJump" data-index="${i}" data-time="${a}">
      ${icon('clock')}${time(a,true)} · ${mins(b-a)} at ${number(m)} m ${icon('right')}</button>`).join('')}
    ${e.signal_holds?.length?'Signal stops are included in approach time. Distances start at this point.':''}
  </div>`;
}
const chainage=m=>m==null?'—':Math.floor(m/100)+'+'+pad(m%100);
function evidence(s,direction) {
  const hint=({posts:s.references.length?'The station limits are documented. Positions on the map are approximate.':
    'Interior posts come from the signal table. The two end positions are estimated.',
    station:'The line’s following rule suggests one block between the two operating points.',
    estimate:'The model divides the distance into equal parts near the '+number(data.settings.block_m)+' m target.',
    uniform:'Hypothetical grid at '+number(data.settings.block_m)+' m. A shorter last interval is possible.',
    custom:'This scenario uses your lengths in both directions. The control retains the original layout.'})[s.basis];
  const refs=s.url?[[s.source,s.url],...s.references.filter(([,url])=>url!==s.url)]:[];
  const source=refs.length?refs.map(([name,url])=>`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(name)} ↗</a>`).join(' · '):esc(s.source||'No line-specific record');
  const mirror=s.mirrored && s.basis==='posts';
  return `<div class="evidence note">${esc(hint)} ${mirror?(direction===1?'The other direction mirrors this layout.':'Intermediate posts here mirror the opposite direction. Their positions are assumed.'):''}
    <div>${s.original!==s.basis?'Network reference · ':''}${source}</div></div>`;
}
async function inspectBlocks(s,direction=1,clock=now) {
  const fixed=data.settings.signal==='fixed';
  modal('Fixed blocks','<div id="spanRead" class="note">Reading block occupations…</div>');
  const loading=$('spanRead');
  let rows=[];
  try {
    if(fixed) rows=(await request('/api/span',{...currentCase(),span:s.id+1})).movements;
  } catch(e) {loading.textContent=e.message;return;}
  if (loading!==$('spanRead') || !$('modal').open) return;
  $('modal').classList.add('wide');
  clock=Math.floor(clock);
  function paint() {
    const bounds=direction===1?s.forward:s.reverse;
    const marks=s.chainages[direction===1?0:1];
    const known=marks.some(m=>m!=null);
    const sizes=blockSizes(bounds),protectedM=bounds.at(-1)-bounds[0];
    const nodes=direction===1?s.nodes:[...s.nodes].reverse();
    const rides=rows.filter(r=>r[0]===direction).sort((a,b)=>a[3]-b[3]);
    const entries=rides.filter(r=>r[1]===1);
    const range=Math.max(maxTime,...rides.map(r=>r[4]));
    $('content').innerHTML=`<div class="spanHeader">
      <div><p class="eyebrow">${blockNames[s.basis]} · ${number(protectedM)} m protected · ${sizes.length} ${sizes.length===1?'block':'blocks'}</p>
      <h2>${esc(stopName(nodes[0]))} <span>→</span> ${esc(stopName(nodes.at(-1)))}</h2></div>
      <button id="reverseSpan" class="outline">${icon('switch')}Reverse</button></div>
      <div class="blockMeta note">${nodes.length>2?'Via '+nodes.slice(1,-1).map(k=>esc(stopName(k))).join(' · ')+' · ':''}${number(s.length)} m between model points</div>
      <div id="blockDrawing"></div>
      ${protectedM!==s.length?`<div class="marginNote"><i></i>Station areas · ${number(bounds[0])} m before and ${number(s.length-bounds.at(-1))} m after the blocks</div>`:''}
      ${fixed?`<div class="blockControl">
        <time id="spanClock"></time>
        <input type="range" min="0" max="${range}" step="1" value="${clock}" id="spanTime" aria-label="Block inspection time">
        <div><button id="priorBlock" class="square" title="Previous train" aria-label="Previous train">${icon('right')}</button>
        <button id="nextBlock" class="outline">Next train ${icon('right')}</button></div></div>`:
        '<p class="movingNote">Moving separation is active. These fixed blocks are shown for reference. Choose fixed signalling to inspect occupations.</p>'}
      <div class="scroll blockScroll"><table class="blockTable">
      <thead><tr><th>Block</th><th>Length${known?' · chainage':''}</th><th>${fixed?'Train':'From'}</th><th>${fixed?'Front in':'To'}</th>${fixed?'<th>Rear clear</th>':''}</tr></thead>
      <tbody id="blockRows"></tbody></table></div>
      <div class="spread blockNote"><small>${fixed?number(entries.length)+' trains in this direction · local service time':'Metres from the starting point'}</small>
      <button class="text" id="spanMap">Show on map ${icon('map')}</button></div>
      ${known?`<div class="chainKey">Railway chainage in hundreds of metres + metres. ${marks.includes(null)?'A dash means no published position is used.':''}</div>`:''}
      ${evidence(s,direction)}
      <div class="actions">
      ${s.basis==='custom'?`<button class="outline" data-action="remove" data-type="layouts" data-index="${editedIndex(s)}">Restore layout</button>`:''}
      ${fixed?`<button class="primary" id="editSpan">${icon('tune')}Edit block lengths</button>`:
      '<button class="primary" id="setFixed">Run fixed blocks</button>'}</div>`;
    $('reverseSpan').onclick=()=>{direction*=-1;paint();};
    $('spanMap').onclick=()=>{
      $('modal').close();
      const l=s.links[direction===1?0:s.links.length-1];
      selectSection(l,false);setLayer('blocks');jump(clock);
      atlas.fitLinks(s.links);
    };
    function update() {
      const current=[];
      if(fixed) {
        $('spanClock').textContent=time(clock,true);
        $('spanTime').value=clock;$('spanTime').setAttribute('aria-valuetext',time(clock,true));
        for(const row of rides) if(row[3]<=clock && clock<row[4]) current[row[1]-1]=row;
        $('priorBlock').disabled=!entries.some(r=>r[3]<clock);
        $('nextBlock').disabled=!entries.some(r=>r[3]>clock);
      }
      $('blockDrawing').innerHTML=blockBar(s,bounds,current);
      $('blockRows').innerHTML=sizes.map((m,i)=>{
        const train=current[i];
        const cells=!fixed?`<td>${number(bounds[i])} m</td><td>${number(bounds[i+1])} m</td>`:
          train?`<td><button class="text" data-ride-at="${i}">${esc(data.trains[train[2]].name)}</button></td><td>${time(train[3],true)}</td><td>${time(train[4],true)}</td>`:
          '<td class="muted">Clear</td><td>—</td><td>—</td>';
        const label=known?`<span class="chainage">${chainage(marks[i])} → ${chainage(marks[i+1])}</span>`:'';
        return `<tr class="${train?'occupied':''}"><td>${pad(i+1)}</td><td>${number(m)} m${label}</td>${cells}</tr>`;
      }).join('');
      $('blockRows').onclick=e=>{
        const target=e.target.closest('[data-ride-at]');if(!target)return;
        const id=current[+target.dataset.rideAt][2];
        now=Math.min(clock,data.trains[id].events.at(-1).arrival-1);selectTrain(id);
        atlas.fitLinks(s.links);
      };
    }
    if (fixed) {
      $('spanTime').oninput=e=>{clock=Number(e.target.value);update();};
      $('priorBlock').onclick=()=>{clock=entries.findLast(r=>r[3]<clock)[3];update();};
      $('nextBlock').onclick=()=>{clock=entries.find(r=>r[3]>clock)[3];update();};
      $('editSpan').onclick=()=>editBlocks(s,nodes,bounds);
    } else $('setFixed').onclick=()=>simulate({...currentCase(),settings:{...data.settings,signal:'fixed'}});
    update();
  }
  paint();
}

function editBlocks(s,nodes,bounds) {
  const a=nodes[0], b=nodes.at(-1), total=bounds.at(-1)-bounds[0];
  const existing=blockSizes(bounds);
  function lengths(value) {
    const parts=value.trim().split(/[ ,]+/);
    if(parts.length>200 || parts.some(x=>!/^\d+$/.test(x) || !Number.isSafeInteger(+x) || +x<1))
      throw Error('Enter 1 to 200 positive whole lengths in metres.');
    return parts.map(Number);
  }
  form('Edit fixed blocks',`<div><p class="eyebrow">${number(total)} m · both directions</p>
    <h2>${esc(stopName(a))} → ${esc(stopName(b))}</h2></div>
    <div class="note">Use the same station limits. Enter lengths in order from ${esc(stopName(a))}, separated by spaces. The opposite direction uses the reverse order for the full day.</div>
    <div class="even">${num('Block count','count',existing.length,1,Math.min(200,total))}<button type="button" class="outline" id="divide">Divide equally</button></div>
    <label>Block lengths in metres<input name="lengths" id="lengths" autocomplete="off" required value="${existing.join(' ')}"></label>
    <div id="sumBlocks" role="status"></div>
    <div class="note">Changes apply only to this span. The control still uses the unedited layout.</div>`,'Apply and replay',f=>{
      const sizes=lengths(f.lengths);
      if(sizes.reduce((a,b)=>a+b,0)!==total)throw Error('The lengths must total '+number(total)+' m.');
      editScenario(sc=>{
        const index=editedIndex(s);
        if(index!==-1)sc.layouts.splice(index,1);
        sc.layouts.push({a,b,lengths:sizes});
      });
    });
  const count=$('content').querySelector('[name=count]');
  function preview() {
    try {
      const sizes=lengths($('lengths').value);
      const sum=sizes.reduce((a,b)=>a+b,0);
      const points=[0];
      sizes.forEach(x=>points.push(points.at(-1)+x));
      $('sumBlocks').innerHTML=`<div class="spread"><small>${sizes.length} blocks</small><span class="mono ${sum===total?'':'late'}">${number(sum)} / ${number(total)} m</span></div>${blockBar({length:sum},points,[],true)}`;
      count.value=sizes.length;
    } catch (e) {$('sumBlocks').textContent=e.message;}
  }
  $('lengths').oninput=preview;
  $('divide').onclick=()=>{
    if(!count.reportValidity())return;
    const n=Number(count.value);
    $('lengths').value=Array.from({length:n},(_,i)=>Math.round((i+1)*total/n)-Math.round(i*total/n)).join(' ');
    preview();
  };
  preview();
}
