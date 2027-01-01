// Timetable queries only. The key is (trip ID, call index), never the
// printed train name. A station may occur more than once in a journey.
import {icon} from './icons.js';

export const clean=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase();
export const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pad=n=>String(n).padStart(2,'0');
export const time=t=>pad(Math.floor(t/3600))+':'+pad(Math.floor((t%3600)/60));
export function readClock(text){
  const match=/^(\d{1,2}):([0-5]\d)$/.exec(text.trim());
  return match?+match[1]*3600+ +match[2]*60:null;
}
export function duration(seconds){
  const h=Math.floor(seconds/3600),m=Math.floor(seconds%3600/60),s=seconds%60;
  return [h&&h+' h',(m||!h&&!s)?m+' min':'',s&&s+' s'].filter(Boolean).join(' ');
}
export function accessNote(t,i){
  const [pickup,drop]=t.access?.[i]||[0,0];
  if(pickup===3&&drop===3)return 'Request stop';
  return [['','No boarding','Call ahead to board','Request pickup'][pickup],
    ['','No alighting','Call ahead to alight','Request drop-off'][drop]].filter(Boolean).join(' · ');
}

export function directTrains(from,to,after){
  const matches=[];
  if(!from||!to||from===to||after==null)return matches;
  for(const {t,i,departure} of from.board){
    if(departure<after||(t.access?.[i]?.[0]??0)===1)continue;
    let stops=0;
    for(let j=i+1;j<t.calls.length;j++){
      const [id,arrival,,published]=t.calls[j];
      if(!published)continue;
      if(id===to.id&&(t.access?.[j]?.[1]??0)!==1){
        matches.push({t,i,j,departure,arrival,stops});break;
      }
      stops++;
    }
  }
  return matches.sort((a,b)=>a.departure-b.departure||a.arrival-b.arrival);
}

export function journeyFinder(net,modal,initial,choose){
  const stations=net.places.filter(s=>s.board.length);
  const fields=['from','to'];
  const selected={from:net.stations.get(initial.from),to:net.stations.get(initial.to)};
  const stationField=key=>`<label class="stationField"><span class="eyebrow">${key==='from'?'From':'To'}</span>
    <input id="${key}Station" autocomplete="off" spellcheck="false" aria-controls="stationOptions" placeholder="Station name" value="${esc(selected[key]?.name)}" required></label>`;
  modal('Direct trains',`<p>${esc(initial.day)} · Published MÁV timetable</p>
    <form id="journeyForm">
      <div class="transfer">${stationField('from')}${stationField('to')}
        <button id="swap" type="button" class="outline" aria-label="Swap stations" title="Swap stations">${icon('swap')}</button></div>
      <div id="stationOptions" hidden></div>
      <div class="row"><label for="after" class="caption">Depart after</label>
        <input id="after" type="text" inputmode="text" maxlength="5" aria-label="Depart after" value="${time(initial.after)}" required>
        <button type="submit" class="primary">Find trains</button></div>
    </form>
    <p id="journeyStatus" role="status"></p><div id="journeys"></div>
    <small>Direct journeys only. Times past 24:00 belong to the same service day. Source flags indicate request stops and boarding restrictions.</small>`);
  const el=id=>document.getElementById(id);
  const form=el('journeyForm'),options=el('stationOptions'),out=el('journeys'),status=el('journeyStatus');
  const input=key=>el(key+'Station');
  let field='from',matches=[];
  function render(){
    out.replaceChildren();
    options.hidden=true;
    const {from,to}=selected;
    const after=readClock(el('after').value);
    if(!from||!to){status.textContent='Select both stations from the list.';return;}
    if(from===to){status.textContent='Choose two different stations.';return;}
    if(after==null){status.textContent='Use hours and minutes, for example 07:30 or 24:15.';return;}
    matches=directTrains(from,to,after);
    const count=matches.length;
    status.textContent=count?count+' direct '+(count===1?'train':'trains')+' from '+time(after):'No direct train matches these stations and this time.';
    if(!count&&after&&directTrains(from,to,0).length){
      out.innerHTML='<button class="outline fill" id="earlier">Show earlier trains</button>';
      el('earlier').onclick=()=>{el('after').value='00:00';render();};
      return;
    }
    out.innerHTML=matches.map(({t,i,j,departure,arrival,stops},index)=>{
      const flags=[accessNote(t,i),accessNote(t,j)].filter(Boolean);
      return `<button type="button" class="listRow" data-result="${index}">
        <span><time>${time(departure)} → ${time(arrival)}</time>
        <small>${esc(t.name)}${flags.length?' · '+esc([...new Set(flags)].join(' · ')):''}</small></span>
        <span class="duration">${duration(arrival-departure)}<small>${stops?stops+' intermediate stop'+(stops===1?'':'s'):'Non-stop'}</small></span>${icon('right')}</button>`;
    }).join('');
    out.scrollTop=0;
  }
  function optionsFor(key){
    field=key;
    const term=clean(input(field).value);
    const other=selected[key==='to'?'from':'to'];
    const entries=stations.filter(s=>s!==other&&(!term||clean(s.name).includes(term)||s.id===term));
    if(term)entries.sort((a,b)=>Number(clean(b.name).startsWith(term))-Number(clean(a.name).startsWith(term)));
    else if(field==='to'&&other){
      const ids=new Set();
      for(const {t,i} of other.board)for(let j=i+1;j<t.calls.length;j++)if(t.calls[j][3])ids.add(t.calls[j][0]);
      entries.sort((a,b)=>Number(ids.has(b.id))-Number(ids.has(a.id)));
    }
    options.innerHTML=entries.slice(0,30).map(s=>`<button type="button" data-option="${esc(s.id)}">${icon('station')}<span>${esc(s.name)}</span><small>${s.board.length} calls</small></button>`).join('')||'<p>No matching station on this date.</p>';
    options.hidden=false;options.scrollTop=0;
  }
  for(const key of fields){
    const box=input(key);
    box.onfocus=()=>{box.select();optionsFor(key);};
    box.oninput=()=>{
      const exact=stations.filter(s=>clean(s.name)===clean(box.value)||s.id===box.value);
      selected[key]=exact.length===1?exact[0]:null;
      out.replaceChildren();status.textContent='';optionsFor(key);
    };
    box.onkeydown=e=>{
      if(!options.hidden&&(e.key==='Enter'||e.key==='ArrowDown')){
        const first=options.querySelector('button');
        e.preventDefault();
        if(e.key==='Enter')first?.click();else first?.focus();
      }else if(!options.hidden&&e.key==='Escape'){
        e.preventDefault();e.stopPropagation();options.hidden=true;
      }
    };
  }
  options.onclick=e=>{
    const button=e.target.closest('[data-option]');if(!button)return;
    const s=net.stations.get(button.dataset.option);
    selected[field]=s;input(field).value=s.name;
    options.hidden=true;
    if(selected.from&&selected.to){render();el('after').focus();}
    else input(selected.from?'to':'from').focus();
  };
  options.onkeydown=e=>{
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){
      e.preventDefault();
      (e.key==='ArrowDown'?e.target.nextElementSibling:e.target.previousElementSibling)?.focus();
    }
  };
  el('swap').onclick=()=>{
    [selected.from,selected.to]=[selected.to,selected.from];
    for(const k of fields)input(k).value=selected[k]?.name||'';
    render();
  };
  el('after').onfocus=()=>{options.hidden=true;};
  el('after').oninput=()=>{out.replaceChildren();status.textContent='';};
  form.onsubmit=e=>{e.preventDefault();render();};
  out.onclick=e=>{
    const b=e.target.closest('[data-result]');if(!b)return;
    const {t,i,j}=matches[Number(b.dataset.result)];
    form.closest('dialog').close();
    choose(t,i,j,{from:selected.from.id,to:selected.to.id,after:readClock(el('after').value)});
  };
  if(selected.from&&selected.to)render();else input(selected.from?'to':'from').focus();
}
