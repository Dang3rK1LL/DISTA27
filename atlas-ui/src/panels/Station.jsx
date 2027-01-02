import {useLayoutEffect,useMemo,useRef,useState} from 'react';
import {accessNote,readClock,time} from '@map/journeys.js';
import {bridgeName,lineName,railName,roadKind,surroundings,tableName,trackName,tunnelTitle} from '@map/features.js';
import {chainage,km,limitLabel} from '@map/route.js';
import {signalTitle} from '@map/overlay.js';
import {delta} from '@map/geography.js';
import {Input} from '@/components/ui/input';
import {Tabs,TabsList,TabsTrigger} from '@/components/ui/tabs';
import {inspect,map,place,useAtlas} from '@/atlas';
import {capital,coord,count,trainLabel,words} from '@/format';
import {Header,Label,Note,Row,Scroll,Section,Source} from '@/parts';

export function Station({s}){
  const tab=useAtlas(q=>q.tab);
  const boards=useMemo(()=>({
    departures:s.board.filter(r=>!r.terminal).map(r=>({...r,sec:r.departure})),
    arrivals:s.board.filter(r=>r.i>0).map(r=>({...r,sec:r.arrival})).sort((a,b)=>a.sec-b.sec)
  }),[s]);
  const kind=s.street?'Tram-train stop':s.meeting==='halt'?'Passenger halt':s.board.length?'Station':'Operating point';
  const shown=s.board.length?tab:'tracks';
  return <>
    <Header title={s.name}>{kind} {s.id}{s.street?', urban track omitted':', '+count(s.links.length,'adjacent link')}</Header>
    {s.board.length>0&&<Tabs value={shown} onValueChange={value=>useAtlas.setState({tab:value,scroll:null})} className="shrink-0 border-b px-5 phone:px-4">
      <TabsList variant="line" className="h-9! w-full justify-start gap-5 p-0">
        {[['departures','Departures',boards.departures.length],['arrivals','Arrivals',boards.arrivals.length],['tracks','Tracks']].map(([key,title,n])=>
          <TabsTrigger key={key} value={key} className="flex-none px-0 after:bottom-[-2px]!">{title}
            {n!=null&&<span className="font-normal text-muted-foreground">{n}</span>}</TabsTrigger>)}
      </TabsList>
    </Tabs>}
    {shown==='tracks'?<Tracks key={s.id} s={s}/>:<Board key={s.id+shown} entries={boards[shown]} arrivals={shown==='arrivals'}/>}
  </>;
}

// Rows are grouped by hour, as on a printed station timetable.
function Board({entries,arrivals}){
  const clock=useAtlas(s=>s.clock),selection=useAtlas(s=>s.selection),list=useRef(null);
  const hours=useMemo(()=>Map.groupBy(entries,r=>Math.floor(r.sec/3600)),[entries]);
  useLayoutEffect(()=>{
    const {scroll}=useAtlas.getState(),box=list.current;
    if(scroll!=null){box.scrollTop=scroll;return;}
    const next=[...box.querySelectorAll('[data-sec]')].find(r=>+r.dataset.sec>=clock);
    box.scrollTop=next?next.offsetTop-30:box.scrollHeight;
  },[clock,entries,selection]);
  return <>
    <div className="flex shrink-0 items-center justify-between border-b px-5 py-2 text-[13px] text-muted-foreground phone:px-4">
      <span>{arrivals?'Arrivals from':'Departures to'}</span><StartTime/>
    </div>
    <div ref={list} data-panel-scroll tabIndex={-1} className="scroll relative min-h-0 flex-1 pb-4 outline-none">
      {[...hours].map(([hour,rows])=><section key={hour} aria-label={'Hour '+hour}>
        <h2 className="sticky top-0 z-1 bg-muted px-5 py-1 text-xs leading-5 font-semibold text-muted-foreground phone:px-4">{String(hour).padStart(2,'0')}:00</h2>
        {rows.map(({t,sec,i})=>{
          const end=place(t.calls.at(arrivals?0:-1)[0]),[label,rest]=trainLabel(t.name),note=accessNote(t,i);
          return <button key={t.id+'/'+i} type="button" data-sec={sec} data-trip={t.id} onClick={()=>inspect(map.net.data.trains[t.id],i)}
            className="grid min-h-10 w-full grid-cols-[44px_48px_minmax(0,1fr)_auto] items-center gap-3 border-b border-border/60 px-5 py-1.5 text-left outline-none transition-colors duration-100 hover:bg-muted active:bg-secondary focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset phone:px-4">
            <time className="text-[15px] font-semibold">{time(sec)}</time>
            <Label className="min-w-full px-1">{label}</Label>
            <span className="min-w-0"><span className="block truncate text-sm font-semibold" title={end}>{end}</span>
              {note&&<span className="block text-xs text-muted-foreground">{note}</span>}</span>
            <span className="max-w-24 truncate text-right text-xs text-muted-foreground" title={t.name}>{rest}</span>
          </button>;
        })}
      </section>)}
      {!entries.length&&<Note className="px-5 py-3">No scheduled {arrivals?'arrivals':'departures'} here on this day.</Note>}
    </div>
  </>;
}
function StartTime(){
  const clock=useAtlas(s=>s.clock),[text,setText]=useState(time(clock)),[wrong,setWrong]=useState(false);
  const apply=()=>{
    const value=readClock(text);
    setWrong(value==null);
    if(value!=null){setText(time(value));useAtlas.setState({clock:value,scroll:null});}
  };
  return <label className="flex items-center gap-2">{wrong?<span role="alert" className="text-destructive">Use HH:MM</span>:'Starting at'}
    <Input value={text} maxLength={5} aria-invalid={wrong} aria-label="Start time" title="Times after 24:00 continue the same service day"
      className="h-7 w-16 text-center text-sm font-semibold text-foreground"
      onChange={e=>{setText(e.target.value);setWrong(false);}} onFocus={e=>e.target.select()} onBlur={apply}
      onKeyDown={e=>{if(e.key==='Enter')apply();}}/></label>;
}

function Tracks({s}){
  const near=useMemo(()=>s.street?null:surroundings(map.geo,s),[s]);
  if(s.street)return <Scroll className="pt-3"><Note>Urban tram tracks are outside the railway drawing. Arrivals and departures are still available from the MÁV timetable.</Note></Scroll>;
  const away=q=>Math.round(delta(q.p,s.p))+' m';
  return <Scroll className="pt-3">
    <Section title="Adjacent links">
      {s.links.map(l=><Row key={l.id} title={place(l.a===s.id?l.b:l.a)} note={lineName(l)+', '+trackName(l)+', '+km(l.metres)}
        value={l.road?.speed?limitLabel(l.road):null} onClick={()=>inspect(l)}/>)}
      <Note>A link lists speeds, block lengths and the distance profile.</Note>
    </Section>
    {near.tunnels.length>0&&<Section title="Tunnels along these links">{near.tunnels.map(t=><TunnelRow key={t.id} t={t}/>)}</Section>}
    {near.bridges.length>0&&<Section title="Overpasses" aside="Within 750 m">
      {near.bridges.map(t=><Row key={t.id} title={bridgeName(t)} note={roadKind(t)+', way '+t.id} value={away(t)} onClick={()=>inspect(t)}/>)}</Section>}
    {near.tables.length>0&&<Section title="Yard equipment" aside="Within 1.5 km">
      {near.tables.map(t=><Row key={t.id} title={tableName(t)} note={count(t.connections.length,'mapped track end')} value={away(t)} onClick={()=>inspect(t)}/>)}</Section>}
    {s.register.length>0&&<Section title="Station instructions">
      {s.register.map((r,i)=><Source key={i} url={map.net.data.signalSources[r.source].url+'#page='+r.page}>
        {[r.code||'Limit',chainage(r.metres),r.track&&r.track+' track',r.side&&r.side+' side','p. '+r.page].filter(Boolean).join(', ')}</Source>)}</Section>}
    <Section title="Signals" aside="Within 750 m">
      {near.signals.map(q=><Row key={q.id} title={q.ref||capital(signalTitle(q))} note={q.ref?capital(words(q.kind))+', '+q.form:capital(q.form)} value={away(q)} onClick={()=>inspect(q)}/>)}
      <Note>{near.signals.length?'Neighbouring lines can share this area.':'No signal with an identified type is mapped here.'}</Note>
    </Section>
    <Section title="Location">
      <Note>{s.id.startsWith('vpe-')?'Model estimate':'Timetable (GTFS)'}: {coord([s.originalLon,s.originalLat])}</Note>
      <Note>Map marker: {coord([s.lon,s.lat])}</Note>
      {s.reference&&<Source url="https://zenodo.org/records/24899606">ERA v12, {s.reference[1]}, line {s.reference[2]}, matched to mapped track</Source>}
      <Note>{s.source||'Station classification unavailable'}</Note>
    </Section>
  </Scroll>;
}
export function TunnelRow({t}){
  const r=t.record;
  return <Row title={tunnelTitle(t)} note={r?'Line '+r.line+', '+chainage(r.start_m)+' to '+chainage(r.end_m):'Mapped alignment'}
    value={r?r.length_m+' m':null} onClick={()=>inspect(t)}/>;
}
export const RailRow=({t,note})=><Row title={railName(t)} note={note||'OpenStreetMap way '+t.id} onClick={()=>inspect(t)}/>;
