import {useDeferredValue,useEffect,useMemo,useState} from 'react';
import {Search as SearchIcon,X} from 'lucide-react';
import {Command as CommandPrimitive} from 'cmdk';
import {time} from '@map/journeys.js';
import {find} from '@map/search.js';
import {bridgeName,roadKind,tableName,tunnelTitle} from '@map/features.js';
import {delta} from '@map/geography.js';
import {km} from '@map/route.js';
import {Command,CommandEmpty,CommandGroup,CommandItem,CommandList} from '@/components/ui/command';
import {InputGroup,InputGroupAddon,InputGroupButton} from '@/components/ui/input-group';
import {Kbd} from '@/components/ui/kbd';
import {inspect,map,place,useAtlas} from '@/atlas';
import {count,trainLabel} from '@/format';
import {Label} from '@/parts';

const key=item=>item.type+' '+item.id;
const Result=({id,item,title,note,label,done})=><CommandItem value={id} onSelect={()=>{done();inspect(item);}}
  className="min-h-11 gap-3 rounded-md px-2 [&>svg:last-child]:hidden">
  {label&&<Label className="min-w-12">{label}</Label>}
  <span className="min-w-0 flex-1"><span className="block truncate font-semibold">{title}</span><span className="block truncate text-xs text-muted-foreground">{note}</span></span>
</CommandItem>;

// Results take the place of the panel, so the map stays in view.
export function Search({narrow}){
  const open=useAtlas(s=>s.search),day=useAtlas(s=>s.day),[text,setText]=useState(''),term=useDeferredValue(text);
  const found=useMemo(()=>{
    if(!open)return null;
    const {x,z}=map.view.pose;
    return {...find(map.net,map.geo,term,[x,z]),away:t=>km(delta(t.p,[x,z]))+' away'};
  },[open,term,day]);
  const [chosen,setChosen]=useState('');
  const done=()=>document.activeElement?.blur();
  const show=search=>{if(useAtlas.getState().search!==search)useAtlas.setState({search});};
  const groups=found&&[
    [term.trim()?'Stations':'Busiest stations',found.stations.map(s=>({item:s,title:s.name,note:s.board.length?count(s.board.length,'timetable call'):'Operating point'}))],
    ['Trains',found.trains.map(t=>{
      const [label,rest]=trainLabel(t.name),[a,b]=[t.calls[0],t.calls.at(-1)];
      return {item:t,label,title:place(a[0])+' – '+place(b[0]),note:[rest,time(a[2])+' to '+time(b[1])].filter(Boolean).join(', ')};
    })],
    ['Tunnels',found.tunnels.map(t=>({item:t,title:tunnelTitle(t),note:t.record?t.record.length_m+' m':'Mapped alignment'}))],
    ['Yard equipment',found.tables.map(t=>({item:t,title:tableName(t)+' '+t.id,note:count(t.connections.length,'mapped track end')+', '+found.away(t)}))],
    ['Bridges',found.bridges.map(t=>({item:t,title:bridgeName(t),note:roadKind(t)+', '+found.away(t)}))]
  ];
  const first=groups?.find(([,rows])=>rows.length)?.[1][0].item,top=first?key(first):'';
  useEffect(()=>{if(!open)setText('');},[open]);
  useEffect(()=>setChosen(top),[term,top]);
  return <Command shouldFilter={false} loop value={chosen} onValueChange={setChosen} label="Find a station, train or structure"
    className={'h-auto shrink-0 rounded-none! bg-transparent p-0 '+(open?'min-h-0 flex-1':'overflow-visible')}>
    <div className="px-5 py-3 phone:px-0 phone:py-0">
      <InputGroup className="h-9 bg-background phone:h-10">
        <CommandPrimitive.Input data-slot="input-group-control" value={text} placeholder={narrow?'Find station or train':'Find a station, train or structure'}
          onValueChange={value=>{setText(value);show(true);}} onFocus={()=>show(true)} onMouseDown={()=>show(true)}
          className="h-full min-w-0 flex-1 bg-transparent px-2 text-sm outline-none placeholder:text-muted-foreground phone:text-base"/>
        <InputGroupAddon><SearchIcon/></InputGroupAddon>
        <InputGroupAddon align="inline-end">{open?<InputGroupButton size="icon-xs" aria-label="Close search" onClick={()=>{done();show(false);}}><X/></InputGroupButton>:<Kbd className="phone:hidden">/</Kbd>}</InputGroupAddon>
      </InputGroup>
    </div>
    {open&&<CommandList className="scroll max-h-none min-h-0 flex-1 border-t px-1 py-1 phone:fixed phone:inset-x-0 phone:top-14 phone:bottom-0 phone:bg-background">
      <CommandEmpty className="px-4 text-muted-foreground">Nothing on this service day matches “{term}”.</CommandEmpty>
      {groups.map(([heading,rows])=>rows.length>0&&<CommandGroup key={heading} heading={heading} className="px-2">
        {rows.map(row=><Result key={key(row.item)} id={key(row.item)} done={done} {...row}/>)}</CommandGroup>)}
    </CommandList>}
  </Command>;
}
