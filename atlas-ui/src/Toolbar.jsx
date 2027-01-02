import {useState} from 'react';
import {CalendarDays,CircleHelp,Maximize,Minimize,Route} from 'lucide-react';
import {useEffect} from 'react';
import {Button} from '@/components/ui/button';
import {Calendar} from '@/components/ui/calendar';
import {Popover,PopoverContent,PopoverTitle,PopoverTrigger} from '@/components/ui/popover';
import {ToggleGroup,ToggleGroupItem} from '@/components/ui/toggle-group';
import {dateRange,findDirect,fullscreen,gotoSpot,loadDay,map,offline,spots,useAtlas} from '@/atlas';
import {fmt,isoDay,shortDay} from '@/format';
import {IconButton,Note} from '@/parts';

const local=day=>new Date(day+'T12:00:00');
function ServiceDay(){
  const day=useAtlas(s=>s.day),[open,setOpen]=useState(false),[state,setState]=useState({});
  const choose=async date=>{
    if(!date||isoDay(date)===day){setOpen(false);return;}
    setState({loading:isoDay(date)});
    try{await loadDay(isoDay(date));setOpen(false);setState({});}
    catch(error){setState({error:error.message});}
  };
  const [first,last]=dateRange.map(local);
  return <Popover open={open} onOpenChange={value=>{setOpen(value);if(value)setState({});}}>
    <PopoverTrigger render={<Button variant="ghost" aria-label={'Service day, '+shortDay(day)}/>}><CalendarDays data-icon="inline-start"/><span className="phone:hidden">{shortDay(day)}</span></PopoverTrigger>
    <PopoverContent align="end" className={offline?'w-72 p-4':'w-auto p-3'}>
      <PopoverTitle className="px-1">Service day</PopoverTitle>
      {offline?<Note className="my-0">This portable copy contains {shortDay(day)}, with {fmt(map.net.data.audit.trains)} trips. The local server can open other days of the MÁV timetable.</Note>:<>
        <Calendar mode="single" required selected={local(state.loading||day)} defaultMonth={local(day)} startMonth={first} endMonth={last}
          disabled={state.loading?true:{before:first,after:last}} weekStartsOn={1} captionLayout="dropdown" onSelect={choose} className="p-0 [--cell-size:--spacing(8)]"/>
        <p role="status" className={'max-w-58 px-1 text-xs '+(state.error?'text-destructive':'text-muted-foreground')}>
          {state.error||(state.loading?'Reading the timetable for '+shortDay(state.loading)+'…':'Changes the timetable only. Tracks and sources stay as they are.')}</p></>}
    </PopoverContent>
  </Popover>;
}
function FullScreen(){
  const [on,setOn]=useState(false);
  useEffect(()=>{
    const update=()=>setOn(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange',update);return ()=>document.removeEventListener('fullscreenchange',update);
  },[]);
  return <IconButton label={on?'Leave full screen':'Full screen'} className="phone:hidden" onClick={fullscreen}>{on?<Minimize/>:<Maximize/>}</IconButton>;
}
export function Tools(){
  const active=useAtlas(s=>s.active?.type==='journey');
  return <div className="flex shrink-0 items-center gap-1 phone:gap-0">
    <Button variant="ghost" aria-label="Direct trains" aria-pressed={active} className="aria-pressed:bg-secondary" onClick={findDirect}><Route data-icon="inline-start"/><span className="phone:hidden">Direct trains</span></Button>
    <ServiceDay/>
    <IconButton label="Guide and sources" keys="?" onClick={()=>useAtlas.setState({dialog:'guide'})}><CircleHelp/></IconButton>
    <FullScreen/>
  </div>;
}
export function Places(){
  const spot=useAtlas(s=>s.spot),day=useAtlas(s=>s.day);
  const shown=spots.filter(s=>s.id==='hu'||day&&map.net.stations.has(s.id));
  return <ToggleGroup value={spot?[spot]:[]} aria-label="Places" spacing={1} onValueChange={([id])=>gotoSpot(id||spot)}
    className="min-w-0 overflow-x-auto [scrollbar-width:none]">
    {shown.map(s=><ToggleGroupItem key={s.id} value={s.id} data-spot={s.id} className="aria-pressed:bg-primary aria-pressed:text-primary-foreground">{s.name}</ToggleGroupItem>)}
  </ToggleGroup>;
}
