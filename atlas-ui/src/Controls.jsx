import {useEffect,useRef} from 'react';
import {Layers as LayersIcon,Minus,Plus,Scan} from 'lucide-react';
import {degrees} from '@map/geography.js';
import {Button} from '@/components/ui/button';
import {Popover,PopoverContent,PopoverTitle,PopoverTrigger} from '@/components/ui/popover';
import {Switch} from '@/components/ui/switch';
import {centre,north,onFrame,setLayer,tilt,useAtlas,zoom} from '@/atlas';
import {IconButton,Note} from '@/parts';

const layers=[
  ['tracks','Tracks'],['stations','Station names'],['tunnels','Tunnels'],['crossings','Road bridges and level crossings'],
  ['signals','Mapped signals','Equipment at its mapped point',<i key="s" className="h-3.5 w-2 rounded-full bg-[#374340]"/>],
  ['posts','Published chainages','Distances from documents, placed by estimate',<i key="p" className="size-2.5 rotate-45 border-2 border-chainage"/>],
  ['relief','Terrain relief'],['buildings','Buildings and trees'],
  ['train','Scale train','Three parked cars that show size. They represent no timetabled service or platform.']
];
function Layers(){
  const state=useAtlas(s=>s.layers);
  return <Popover>
    <IconButton side="left" label="Map layers" render={<PopoverTrigger render={<Button variant="ghost" size="icon" aria-label="Map layers"/>}/>}><LayersIcon/></IconButton>
    <PopoverContent side="left" align="end" sideOffset={10} className="scroll max-h-(--available-height) w-80 gap-0 p-4 phone:w-[min(20rem,calc(100vw-5rem))]">
      <PopoverTitle className="mb-1">Map layers</PopoverTitle>
      {layers.map(([key,title,note,mark])=><label key={key} className="flex items-start justify-between gap-4 py-1.5">
        <span><span className="flex items-center gap-2">{title}{mark}</span>{note&&<span className="block text-xs text-muted-foreground">{note}</span>}</span>
        <Switch className="mt-0.5" data-layer={key} checked={state[key]} onCheckedChange={value=>setLayer(key,value)}/></label>)}
      <Note className="mt-2 mb-0 border-t pt-2.5 text-xs">Platforms, equipment and buildings appear as you zoom in. From a distance, dashed lines are estimated connections.</Note>
    </PopoverContent>
  </Popover>;
}
function Compass(){
  const needle=useRef(null);
  useEffect(()=>onFrame(({pose})=>{needle.current.style.transform='rotate('+pose.yaw+'rad)';}),[]);
  return <IconButton side="left" label="Reset north" className="size-9" onClick={north}>
    <svg ref={needle} viewBox="0 0 42 42" className="size-8!" aria-hidden="true">
      <text x="21" y="10" fontSize="10" fontWeight="600" textAnchor="middle" fill="currentColor">N</text>
      <path d="M21 13 26 24H16Z" fill="#be462a"/><path d="M21 35 16 24H26Z" fill="#4a5455"/></svg></IconButton>;
}
const group='flex flex-col rounded-lg border border-black/10 bg-background p-0.5 shadow-[0_1px_3px_#1f27231f]';
export function Controls({compass=true}){
  return <div className="absolute right-4 z-5 flex flex-col gap-2 phone:right-3" style={{bottom:'calc(var(--covered) + 34px)'}} role="group" aria-label="Camera controls">
    {compass&&<div className={group}><Compass/></div>}
    <div className={group+' [&_button]:size-9'}>
      <IconButton side="left" label="Zoom in" keys="+" onClick={()=>zoom(.62)}><Plus/></IconButton>
      <IconButton side="left" label="Zoom out" keys="-" onClick={()=>zoom(1.63)}><Minus/></IconButton>
      <IconButton side="left" label="Change camera tilt" className="phone:max-[700px]:hidden" onClick={tilt}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m2 18 10-4 10 4-10 4zM7 11 11 4a8 8 0 0 1 7 6m-4-1 4 2 2-4"/></svg></IconButton>
      <IconButton side="left" label="Frame the selection" onClick={centre}><Scan/></IconButton>
    </div>
    <div className={group+' [&_button]:size-9'}><Layers/></div>
  </div>;
}

// The camera moves every frame, so these write to the page directly.
export function MapFooter(){
  const text=useRef(null),bar=useRef(null),coords=useRef(null);
  useEffect(()=>onFrame(({pose,metres,w})=>{
    const target=metres*(w<765?54:92),unit=10**Math.floor(Math.log10(target)),size=unit*([5,2,1].find(n=>n*unit<=target)||1);
    text.current.textContent=size<1000?size+' m':size/1000+' km';
    bar.current.style.width=size/metres+'px';
    const [lon,lat]=degrees(pose.x,pose.z);
    coords.current.textContent=lat.toFixed(5)+'° N  '+lon.toFixed(5)+'° E';
  }),[]);
  return <footer className="pointer-events-none absolute right-4 left-[calc(var(--panel)+16px)] z-4 flex items-end gap-4 text-xs whitespace-nowrap text-foreground phone:right-3 phone:left-3" style={{bottom:'calc(var(--covered) + 8px)'}}>
    <span className="flex items-end gap-2 rounded-sm bg-background/80 px-1.5 py-0.5"><i ref={bar} className="mb-[3px] block h-[6px] border-x-[1.5px] border-b-[1.5px] border-current"/><span ref={text}/></span>
    <button type="button" className="pointer-events-auto -ml-2 rounded-sm bg-background/80 px-1.5 py-0.5 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring" onClick={()=>useAtlas.setState({dialog:'sources'})}>© OpenStreetMap contributors, Mapzen</button>
    <span ref={coords} className="ml-auto rounded-sm bg-background/80 px-1.5 py-0.5 whitespace-pre tight:hidden"/>
  </footer>;
}
