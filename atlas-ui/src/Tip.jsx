import {useLayoutEffect,useRef} from 'react';
import {bridgeName,lineName,railName,roadKind,tableName,trackName} from '@map/features.js';
import {clamp} from '@map/geography.js';
import {chainage,limitLabel} from '@map/route.js';
import {signalTitle} from '@map/overlay.js';
import {place,useTip} from '@/atlas';
import {count} from '@/format';

function describe(item){
  const t=item.tunnel||item;
  switch(item.type){
    case 'station':return [item.name,item.board.length?count(item.board.length,'timetable call'):'Operating point'];
    case 'signal':return [signalTitle(item),'Mapped point, '+(item.form||'type unspecified')];
    case 'post':return [item.kind+' '+chainage(item.chain),'Published distance, estimated location'];
    case 'link':return [place(item.a)+' – '+place(item.b),[lineName(item),trackName(item),limitLabel(item.road)].join(', ')];
    case 'tunnel':case 'portal':return [t.title,[t.record&&t.record.length_m+' m',item.tunnel?'tunnel entrance':'underground track'].filter(Boolean).join(', ')];
    case 'table':return [tableName(item),count(item.connections.length,'mapped track end')];
    case 'overpass':return [bridgeName(item),roadKind(item)+', way '+item.id];
    case 'crossing':return ['Level crossing','OpenStreetMap node '+item.id];
    default:return [railName(item),'Mapped '+(item.type==='rail'?'track':'platform')+', way '+item.id];
  }
}
export function Tip(){
  const {item,x,y}=useTip(),box=useRef(null);
  useLayoutEffect(()=>{
    const el=box.current;if(!el)return;
    el.style.transform=`translate(${clamp(x+13,5,innerWidth-el.offsetWidth-8)}px,${Math.max(6,y-el.offsetHeight-13)}px)`;
  });
  if(!item)return null;
  const [title,note]=describe(item);
  return <div ref={box} id="tip" className="pointer-events-none fixed top-0 left-0 z-20 max-w-[min(360px,92vw)] rounded-md bg-foreground px-2.5 py-1.5 text-[13px] leading-snug font-semibold text-background">{title}<span className="block text-xs font-normal text-background/75">{note}</span></div>;
}
