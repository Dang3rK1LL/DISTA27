// Timetable queries only. The key is (trip ID, call index), never the
// printed train name. A station may occur more than once in a journey.
export const clean=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase();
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
