import {useEffect,useRef} from 'react';
import {ChevronLeft,ChevronRight} from 'lucide-react';
import {clamp,mix} from '@map/geography.js';
import {chainage,km,limitLabel} from '@map/route.js';
import {time} from '@map/journeys.js';
import {Button} from '@/components/ui/button';
import {Select,SelectContent,SelectGroup,SelectItem,SelectTrigger,SelectValue} from '@/components/ui/select';
import {ToggleGroup,ToggleGroupItem} from '@/components/ui/toggle-group';
import {centre,map,move,neighbour,openPoint,openSection,pointAt,setMode,step,track,useAtlas} from '@/atlas';
import {IconButton} from '@/parts';

const ink={line:'#4c5a57',fill:'#e9eeeb',grid:'#e4e9e6',text:'#5a6568',cursor:'#c7482a',rise:'#b5582f',fall:'#1c789e',post:'#a8622a',stop:'#1d2528'};
const camera='px-2.5! aria-pressed:border-primary aria-pressed:bg-primary aria-pressed:text-primary-foreground';
const modes=[['stops','Stops'],['posts','Signals'],['grades','Grades']];

function tickStep(total,width){
  const rough=total/Math.max(2,width/110),unit=10**Math.floor(Math.log10(rough));
  return unit*[1,2,5,10].find(n=>n*unit>=rough);
}
function paint(canvas){
  const {path,samples,marks,metres,mode}=useAtlas.getState(),w=canvas.clientWidth,h=canvas.clientHeight;
  if(!path||!w||!h)return;
  const dpr=Math.min(devicePixelRatio,2),c=canvas.getContext('2d');
  canvas.width=w*dpr;canvas.height=h*dpr;c.scale(dpr,dpr);
  c.font='400 11px "Plex Sans",sans-serif';c.textBaseline='middle';
  const base=h-26,lo=Math.min(...samples),hi=Math.max(...samples),{total}=path;
  const x=m=>w*m/total,y=n=>base-5-(base-17)*(n-lo)/Math.max(hi-lo,8);
  const gap=tickStep(total,w);
  c.fillStyle=ink.text;
  for(let m=0;m<=total;m+=gap){
    const at=Math.round(x(m))+.5,label=(gap<1000?(m/1000).toFixed(gap<100?2:1):m/1000)+' km';
    c.fillStyle=ink.grid;c.fillRect(at-.5,0,1,base);
    c.fillStyle=ink.text;c.textAlign=m?'center':'left';
    if(!m||x(m)+20<w)c.fillText(label,m?at:0,h-6);
  }
  c.beginPath();
  samples.forEach((n,i)=>c.lineTo(i*w/(samples.length-1),y(n)));
  c.strokeStyle=ink.line;c.lineWidth=1.75;c.lineJoin='round';c.stroke();
  c.lineTo(w,base);c.lineTo(0,base);c.closePath();c.globalCompositeOperation='destination-over';
  c.fillStyle=ink.fill;c.fill();c.globalCompositeOperation='source-over';
  // Gaps in this strip mean that no signed gradient is known.
  for(const {from,to,grade} of marks.grades){
    c.fillStyle=grade>0?ink.rise:grade<0?ink.fall:ink.text;c.fillRect(x(from),base+2,Math.max(2,x(to-from)-1),5);
  }
  if(mode==='posts')for(const post of marks.posts){c.fillStyle=ink.post;c.fillRect(x(post.at)-1,base-12,2,12);}
  if(path.t)for(const stop of path.calls){
    c.beginPath();c.arc(clamp(x(stop.at),3,w-3),base,2.5,0,Math.PI*2);c.fillStyle=ink.stop;c.fill();
  }
  const offset=metres/total*(samples.length-1),n=mix(samples[Math.floor(offset)],samples[Math.ceil(offset)],offset%1);
  const u=clamp(x(metres),6,w-6);
  c.fillStyle=ink.cursor;c.fillRect(u-.75,0,1.5,base);
  c.beginPath();c.arc(u,y(n),5,0,Math.PI*2);c.fill();c.strokeStyle='#fff';c.lineWidth=2;c.stroke();
}

function Plot({title}){
  const canvas=useRef(null),{path,samples,marks}=useAtlas(s=>s),metres=useAtlas(s=>s.metres),mode=useAtlas(s=>s.mode);
  useEffect(()=>{paint(canvas.current);},[path,metres,mode]);
  useEffect(()=>{
    const watch=new ResizeObserver(()=>paint(canvas.current));
    watch.observe(canvas.current);return ()=>watch.disconnect();
  },[]);
  return <div>
    <div className="relative h-[104px] rounded-sm outline-offset-4 has-focus-visible:outline-2 has-focus-visible:outline-ring phone:h-[72px]">
      <canvas ref={canvas} aria-hidden="true" className="absolute inset-0 size-full"/>
      <input type="range" min="0" max={path.total} step="1" value={metres} aria-label="Distance along the route in metres"
        aria-valuetext={title+', '+km(metres)+' of '+km(path.total)}
        className="absolute inset-0 m-0 size-full cursor-ew-resize appearance-none opacity-0"
        onChange={e=>move(+e.target.value,{focus:useAtlas.getState().follow})}/>
    </div>
    <div className="mt-1 flex gap-4 whitespace-nowrap text-xs text-muted-foreground phone:hidden">
      <span>Ground surface {Math.round(Math.min(...samples))} to {Math.round(Math.max(...samples))} m, estimated</span>
      {marks.grades.length>0&&<><span className="flex items-center gap-1.5"><i className="h-[5px] w-4" style={{background:ink.rise}}/>Climb</span>
        <span className="flex items-center gap-1.5"><i className="h-[5px] w-4" style={{background:ink.fall}}/>Descent</span><span className="max-[1240px]:hidden">Published rail gradients, gaps are unknown</span></>}
    </div>
  </div>;
}
const Reading=({label,children,className=''})=><div className={'min-w-0 '+className}><dt className="text-xs text-muted-foreground">{label}</dt><dd className="truncate text-sm font-semibold">{children}</dd></div>;

export function Profile({ref}){
  const {path,marks,metres,mode,follow}=useAtlas();
  const {leg,p,grade,post,block,call,radius}=pointAt(),{l,rev}=leg;
  const named=post&&mode==='posts'?post.item.kind+' '+chainage(post.item.chain):call?.s.name;
  const clock=call&&!(post&&mode==='posts')&&call.arr!==undefined?time(call===path.calls.at(-1)?call.arr:call.dep):'';
  const ends=[rev?l.b:l.a,rev?l.a:l.b].map(id=>map.net.stations.get(id).name);
  const title=named||ends.join(' to ');
  const options=modes.filter(([key])=>marks[key].length).map(([value,label])=>({value,label:label+' ('+marks[value].length+')'}));
  const slope=grade?.grade;
  return <section ref={ref} aria-label="Distance and gradient"
    className="absolute right-0 bottom-0 left-(--panel) z-10 border-t bg-background px-5 pt-3 pb-3 phone:left-0 phone:px-4 phone:pt-2 phone:pb-2">
    <div className="mb-2.5 flex items-center gap-2 max-[900px]:mb-1 max-[900px]:flex-wrap max-[900px]:gap-x-1 max-[900px]:gap-y-0.5">
      <IconButton side="top" label="Previous point" keys="[" disabled={!neighbour(-1)} onClick={()=>step(-1)}><ChevronLeft/></IconButton>
      <IconButton side="top" label="Next point" keys="]" disabled={!neighbour(1)} onClick={()=>step(1)}><ChevronRight/></IconButton>
      <Select items={options} value={mode} onValueChange={setMode}>
        <SelectTrigger size="sm" aria-label="Step between"><SelectValue/></SelectTrigger>
        <SelectContent alignItemWithTrigger={false} side="top" align="start"><SelectGroup>{options.map(o=><SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
      <Button id="point" variant="ghost" size="sm" className="min-w-0 shrink justify-start text-sm max-[900px]:order-last max-[900px]:-ml-2.5 max-[900px]:max-w-full" onClick={openPoint} title={title+'. Open details'}>
        <span className="truncate">{title}</span>{clock&&<span className="font-normal text-muted-foreground">{clock}</span>}</Button>
      <ToggleGroup value={[follow?'track':'route']} size="sm" spacing={0} variant="outline" className="ml-auto shrink-0" aria-label="Camera"
        onValueChange={([value])=>{if(value==='track')track(true);else if(value==='route'||!follow)centre();else track(true);}}>
        <ToggleGroupItem value="route" className={camera}>Overview</ToggleGroupItem><ToggleGroupItem value="track" className={camera}>Track view</ToggleGroupItem>
      </ToggleGroup>
    </div>
    <dl className="mb-2 grid grid-cols-[88px_120px_120px_120px_minmax(0,1fr)] gap-4 max-[1180px]:grid-cols-[70px_100px_90px_minmax(0,1fr)] phone:mb-1 phone:grid-cols-[64px_1fr_1fr] phone:gap-3">
      <Reading label="Distance">{km(metres)}</Reading>
      <div className="min-w-0"><dt className="text-xs text-muted-foreground">Maximum speed</dt>
        <dd className="truncate text-sm font-semibold">{l.street?limitLabel(l.road).replace('No maximum matched','Unknown'):<button type="button" title="Open the section and its sources" onClick={()=>openSection()}
          className="rounded-sm underline decoration-border underline-offset-3 outline-none transition-colors hover:decoration-current focus-visible:ring-2 focus-visible:ring-ring">{l.road?.speed?limitLabel(l.road):'Unknown'}</button>}</dd></div>
      <Reading label="Rail gradient">{slope==null?'Unknown':(slope>0?'+':'')+slope+'‰'}</Reading>
      <Reading label="Surface height" className="max-[1180px]:hidden">{Math.round(map.geo.height(p[0],p[1]))} m est.</Reading>
      <Reading label={block?'Signal block':'Alignment'} className="max-[900px]:hidden">{block?block.metres+' m, '+chainage(block.a)+' to '+chainage(block.b):
        (l.evidence==='osm'?'Mapped':'Estimated')+(radius?', radius about '+Math.round(radius)+' m':'')}</Reading>
    </dl>
    <Plot title={title}/>
  </section>;
}
