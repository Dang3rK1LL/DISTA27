import {useMemo,useState} from 'react';
import {ArrowUpDown} from 'lucide-react';
import {accessNote,clean,directTrains,duration,readClock,time} from '@map/journeys.js';
import {Button} from '@/components/ui/button';
import {Combobox,ComboboxContent,ComboboxEmpty,ComboboxInput,ComboboxItem,ComboboxList} from '@/components/ui/combobox';
import {Input} from '@/components/ui/input';
import {map,openResult,useAtlas} from '@/atlas';
import {count,fmt,longDay,trainLabel} from '@/format';
import {Header,IconButton,Label,Note,Scroll} from '@/parts';

const setQuery=change=>useAtlas.setState(s=>({query:{...s.query,...change}}));
function StationField({id,label,stations,value,reachable}){
  const [text,setText]=useState(null);
  const items=useMemo(()=>{
    const term=text==null?'':clean(text);
    if(!term)return reachable?[...stations].sort((a,b)=>reachable.has(b.id)-reachable.has(a.id)).slice(0,30):stations.slice(0,30);
    return stations.filter(s=>s.id===term||clean(s.name).includes(term))
      .sort((a,b)=>clean(b.name).startsWith(term)-clean(a.name).startsWith(term)).slice(0,30);
  },[text,stations,reachable]);
  return <div className="grid grid-cols-[44px_1fr] items-center">
    <label htmlFor={id} className="text-[13px] text-muted-foreground">{label}</label>
    <Combobox items={items} filter={null} value={value} autoHighlight itemToStringLabel={s=>s?.name??''} isItemEqualToValue={(a,b)=>a.id===b.id}
      onValueChange={s=>{setQuery({[id]:s?.id??null});setText(null);}}
      onInputValueChange={(next,{reason})=>setText(reason==='input-change'?next:null)}>
      <ComboboxInput id={id} placeholder="Station name" showTrigger={false} className="h-9" onFocus={e=>e.target.select()}/>
      <ComboboxContent>
        <ComboboxEmpty>No matching station on this day.</ComboboxEmpty>
        <ComboboxList>{s=><ComboboxItem key={s.id} value={s} className="py-1.5 pr-2 pl-2 [&>span:last-child:has(svg)]:hidden">
          <span className="min-w-0 flex-1 truncate font-semibold">{s.name}</span>
          <span className="text-xs text-muted-foreground">{fmt(s.board.length)} calls</span></ComboboxItem>}</ComboboxList>
      </ComboboxContent>
    </Combobox>
  </div>;
}

export function Journey(){
  const {from,to,after}=useAtlas(s=>s.query),day=useAtlas(s=>s.day),{net}=map;
  const a=net.stations.get(from)||null,b=net.stations.get(to)||null;
  const [text,setText]=useState(time(after)),wrong=readClock(text)==null;
  const stations=useMemo(()=>net.places.filter(s=>s.board.length),[net]);
  const ahead=useMemo(()=>{
    if(!a)return null;
    const ids=new Set();
    for(const {t,i} of a.board)for(let j=i+1;j<t.calls.length;j++)if(t.calls[j][3])ids.add(t.calls[j][0]);
    return ids;
  },[a]);
  const all=useMemo(()=>a&&b?directTrains(a,b,0):[],[a,b]);
  const trains=all.filter(r=>r.departure>=after);
  const status=!a||!b?'Choose two stations to compare their direct trains.':a===b?'Choose two different stations.':
    !all.length?'No direct train runs between these stations on this day.':
    !trains.length?'No direct train leaves after '+time(after)+'.':null;
  const changeTime=value=>{setText(value);const clock=readClock(value);if(clock!=null)setQuery({after:clock});};
  return <>
    <Header title="Direct trains">{longDay(day)}</Header>
    <form className="shrink-0 border-b px-5 pb-4 phone:px-4" onSubmit={e=>e.preventDefault()}>
      <div className="grid grid-cols-[1fr_32px] items-center gap-2">
        <div className="grid gap-2">
          <StationField key={'from'+from} id="from" label="From" stations={stations} value={a}/>
          <StationField key={'to'+to} id="to" label="To" stations={stations} value={b} reachable={ahead}/>
        </div>
        <IconButton label="Swap stations" type="button" onClick={()=>setQuery({from:to,to:from})}><ArrowUpDown/></IconButton>
      </div>
      <label className="mt-2 grid grid-cols-[44px_72px_1fr] items-center text-[13px] text-muted-foreground">After
        <Input value={text} maxLength={5} aria-invalid={wrong} aria-label="Depart after" className="h-9 text-center text-sm font-semibold text-foreground"
          onChange={e=>changeTime(e.target.value)} onFocus={e=>e.target.select()}/>
        {wrong&&<span role="alert" className="pl-3 text-destructive">Use HH:MM, such as 07:30</span>}</label>
    </form>
    <Scroll className="px-0 phone:px-0">
      {status?<div className="px-5 py-3 phone:px-4" role="status"><Note>{status}</Note>
        {all.length>0&&!trains.length&&<Button variant="outline" size="sm" onClick={()=>changeTime('00:00')}>Show earlier trains</Button>}</div>:
        <p role="status" className="sticky top-0 z-1 bg-muted px-5 py-1 text-xs leading-5 font-semibold text-muted-foreground phone:px-4">{count(trains.length,'direct train')}</p>}
      {a!==b&&trains.map(({t,i,j,departure,arrival,stops})=>{
        const [label,rest]=trainLabel(t.name),notes=[...new Set([accessNote(t,i),accessNote(t,j)].filter(Boolean))];
        return <button key={t.id+'/'+i} type="button" data-result onClick={()=>openResult({t,i,j})}
          className="grid min-h-12 w-full grid-cols-[48px_1fr_auto] items-center gap-3 border-b border-border/60 px-5 py-2 text-left outline-none transition-colors duration-100 hover:bg-muted active:bg-secondary focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset phone:px-4">
          <Label className="min-w-full px-1">{label}</Label>
          <span className="min-w-0"><span className="block text-[15px] font-semibold">{time(departure)} – {time(arrival)}</span>
            {(rest||notes.length>0)&&<span className="block truncate text-xs text-muted-foreground">{[rest,...notes].filter(Boolean).join(', ')}</span>}</span>
          <span className="text-right text-[13px]">{duration(arrival-departure)}<span className="block text-xs text-muted-foreground">{stops?count(stops,'stop')+' between':'Non-stop'}</span></span>
        </button>;
      })}
      <Note className="px-5 pt-2 phone:px-4">Published MÁV timetable, direct journeys only. Times past 24:00 belong to the same service day.</Note>
    </Scroll>
  </>;
}
