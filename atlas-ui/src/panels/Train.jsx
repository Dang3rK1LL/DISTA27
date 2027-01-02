import {useEffect,useRef} from 'react';
import {accessNote,duration,time} from '@map/journeys.js';
import {km} from '@map/route.js';
import {cn} from 'cn';
import {Button} from '@/components/ui/button';
import {findDirect,move,useAtlas,wholeTrain} from '@/atlas';
import {count} from '@/format';
import {Header,Note,Scroll} from '@/parts';

export function Train({t}){
  const path=useAtlas(s=>s.path),metres=useAtlas(s=>s.metres),depth=useAtlas(s=>s.depth),{calls,legs,total}=path;
  const first=calls[0],last=calls.at(-1),here=calls.findLast(c=>c.at===metres),list=useRef(null);
  const current=here?.i;
  useEffect(()=>{
    // Keep the stop under the cursor in view without moving the page.
    const box=list.current.closest('[data-panel-scroll]'),row=list.current.querySelector('[aria-current]');
    if(!row)return;
    const top=row.offsetTop-box.offsetTop;
    if(top<box.scrollTop+30||top+row.offsetHeight>box.scrollTop+box.clientHeight)box.scrollTop=top-box.clientHeight*.35;
  },[current]);
  return <>
    <Header title={t.name}>{first.s.name} to {last.s.name}</Header>
    <div className={cn('flex shrink-0 flex-wrap gap-x-4 gap-y-0.5 border-b px-5 pb-3 text-[13px] text-muted-foreground phone:px-4 phone:pb-2',depth>0&&'pl-12 phone:pl-11')}>
      <span>{t.operator}</span><span>{duration(last.arr-first.dep)}</span><span>{count(calls.length,'stop')}</span><span>{km(total)} est.</span>
    </div>
    {t.range&&<div className="flex shrink-0 gap-2 border-b px-5 py-2.5 phone:px-4">
      <Button variant="outline" size="sm" onClick={findDirect}>Other departures</Button>
      <Button variant="outline" size="sm" onClick={wholeTrain}>Full train route</Button></div>}
    <Scroll className="px-0 phone:px-0">
      <div className="sticky top-0 z-1 grid grid-cols-[42px_42px_12px_1fr] gap-3 bg-muted px-5 py-1 text-xs leading-5 font-semibold text-muted-foreground phone:px-4">
        <span>Arr.</span><span>Dep.</span><span/><span>Published stops</span></div>
      <ol ref={list}>
        {calls.map(({s,i,arr,dep,at},j)=>{
          const end=j===calls.length-1,chosen=i===here?.i,note=accessNote(t,i);
          return <li key={i}><button type="button" aria-current={chosen?'location':undefined} onClick={()=>move(at,{focus:true,animate:true})}
            className={cn('grid min-h-10 w-full grid-cols-[42px_42px_12px_1fr] items-center gap-3 px-5 text-left text-sm outline-none transition-colors duration-100 hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset phone:px-4',chosen&&'bg-secondary hover:bg-secondary')}>
            <time className="text-muted-foreground">{j?time(arr):''}</time>
            <time className="font-semibold">{end?'':time(dep)}</time>
            <span className="relative h-full min-h-10 justify-self-center" aria-hidden="true">
              <i className={cn('absolute left-1/2 w-[3px] -translate-x-1/2 bg-route',j?'top-0':'top-1/2',end?'bottom-1/2':'bottom-0')}/>
              <i className={cn('absolute top-1/2 left-1/2 size-[11px] -translate-1/2 rounded-full border-[2.5px] border-route',chosen?'bg-route ring-3 ring-route/20':'bg-background')}/></span>
            <span className="min-w-0 py-1.5"><span className="block font-semibold break-words">{s.name}</span>
              {(dep-arr>=300&&j>0&&!end||note)&&<span className="block text-xs text-muted-foreground">
                {[dep-arr>=300&&j>0&&!end&&duration(dep-arr)+' stop',note].filter(Boolean).join(', ')}</span>}</span>
          </button></li>;
        })}
      </ol>
      <Note className="px-5 pt-3 phone:px-4">{legs.some(r=>r.l.street)?'Scheduled calls. Urban tracks are omitted from the map.':'Scheduled calls. The line shows one possible route through the network.'} GTFS trip {t.id}</Note>
    </Scroll>
  </>;
}
