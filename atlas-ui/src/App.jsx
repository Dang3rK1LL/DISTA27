import {useEffect,useLayoutEffect,useRef,useState,useSyncExternalStore} from 'react';
import {cn} from 'cn';
import {TooltipProvider} from '@/components/ui/tooltip';
import {Toaster} from '@/components/ui/sonner';
import {map,start,useAtlas} from '@/atlas';
import {Controls,MapFooter} from '@/Controls';
import {Guide} from '@/Guide';
import {Profile} from '@/Profile';
import {Search} from '@/Search';
import {Tip} from '@/Tip';
import {Places,Tools} from '@/Toolbar';
import {Crossing,Post,Signal,Table,Track,Tunnel} from '@/panels/Feature';
import {Home} from '@/panels/Home';
import {Journey} from '@/panels/Journey';
import {Link} from '@/panels/Link';
import {Station} from '@/panels/Station';
import {Train} from '@/panels/Train';

// The portable copy embeds the mark in the page icon.
const mark=document.querySelector('link[rel=icon]').href;
const narrow=matchMedia('(width < 765px)');
const usePhone=()=>useSyncExternalStore(f=>{narrow.addEventListener('change',f);return ()=>narrow.removeEventListener('change',f);},()=>narrow.matches);

function Brand({className}){
  return <div className={cn('flex shrink-0 items-center whitespace-nowrap select-none',className)}>
    <img src={mark} alt="" className="mr-2 w-8"/>
    <b className="font-display text-[27px] leading-[.9] font-bold tracking-[.1px]">DISTA<span className="text-[#818889]">27</span></b>
    <small className="ml-3.5 border-l border-[#d5dad8] pl-3.5 text-sm leading-[1.4] font-semibold text-muted-foreground">Rail atlas</small>
  </div>;
}
function Panel(){
  const item=useAtlas(s=>s.active);
  switch(item?.type){
    case undefined:return <Home/>;
    case 'station':return <Station s={item}/>;
    case 'trip':return <Train t={item}/>;
    case 'link':return <Link l={item}/>;
    case 'journey':return <Journey/>;
    case 'tunnel':return <Tunnel t={item}/>;
    case 'signal':return <Signal s={item}/>;
    case 'post':return <Post m={item}/>;
    case 'table':return <Table t={item}/>;
    case 'overpass':case 'crossing':return <Crossing t={item}/>;
    default:return <Track l={item}/>;
  }
}

// On a phone the panel is a sheet with two heights.
function Sheet({tall,setTall,children,ref}){
  const drag=useRef(null);
  return <aside ref={ref} aria-label="Selected feature" className="sheet absolute inset-x-0 z-9 flex flex-col overflow-hidden rounded-t-xl border-t bg-background shadow-[0_-4px_18px_#1f272314]"
    style={{bottom:'var(--strip)',height:tall?'calc(100dvh - 104px - var(--strip))':'min(40dvh, 330px)'}}>
    <button type="button" aria-expanded={tall} aria-label={tall?'Shrink panel':'Expand panel'} className="flex h-5 shrink-0 touch-none items-center justify-center outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
      onPointerDown={e=>{drag.current=e.clientY;e.currentTarget.setPointerCapture(e.pointerId);}}
      onPointerUp={e=>{const d=e.clientY-drag.current;if(Math.abs(d)>12){setTall(d<0);drag.current='moved';}}}
      onClick={()=>{if(drag.current!=='moved')setTall(!tall);drag.current=null;}}>
      <i className="h-1 w-9 rounded-full bg-input"/></button>
    {children}
  </aside>;
}

function Page(){
  const phone=usePhone(),{path,clear,search,selection}=useAtlas();
  const strip=useRef(null),sheet=useRef(null),side=useRef(null),[tall,setTall]=useState(false),root=useRef(null);
  useLayoutEffect(()=>{setTall(false);},[selection]);
  useLayoutEffect(()=>{
    const measure=()=>{
      const low=strip.current?.offsetHeight||0,high=sheet.current?.offsetHeight||0,box=root.current;
      box.style.setProperty('--strip',low+'px');
      box.style.setProperty('--covered',low+Math.min(high,innerHeight*.5)+'px');
      map.view.layout(phone?{left:0,right:52,top:96,bottom:low+Math.min(high,innerHeight*.45)}:{left:side.current.offsetWidth,right:60,top:52,bottom:low});
    };
    measure();
    const watch=new ResizeObserver(measure);
    for(const el of [strip.current,sheet.current,side.current])if(el)watch.observe(el);
    addEventListener('resize',measure);
    return ()=>{watch.disconnect();removeEventListener('resize',measure);};
  },[phone,path!=null,clear]);
  const profile=path&&<Profile ref={strip}/>;
  return <div ref={root} className={cn('contents',clear&&'[&>*]:hidden!')}>
    {phone?<>
      <header className="absolute inset-x-0 top-0 z-20 border-b bg-background">
        <div className="flex h-14 items-center gap-2 px-3"><img src={mark} alt="DISTA27 rail atlas" className="w-8 shrink-0"/><div className="min-w-0 flex-1"><Search narrow/></div>{!search&&<Tools/>}</div>
        {!search&&<div className="flex overflow-hidden px-2 pb-1.5"><Places/></div>}
      </header>
      <Sheet ref={sheet} tall={tall} setTall={setTall}><Panel/></Sheet>
    </>:<>
      <aside ref={side} aria-label="Atlas" className="absolute inset-y-0 left-0 z-10 flex w-(--panel) flex-col border-r bg-background">
        <Brand className="h-(--bar) px-5"/>
        <div className={cn('flex min-h-0 flex-col',search?'flex-1':'shrink-0')}><Search/></div>
        <div hidden={search} className="min-h-0 flex-1 flex-col border-t not-[[hidden]]:flex"><Panel/></div>
      </aside>
      <header className="absolute top-0 right-0 left-(--panel) z-10 flex h-(--bar) items-center justify-between gap-3 border-b bg-background px-3"><Places/><Tools/></header>
    </>}
    {profile}
    <Controls compass={!phone||!path}/><MapFooter/><Tip/>
  </div>;
}

function Opening(){
  const {stage,failure}=useAtlas();
  return <section role="status" className="fixed inset-0 z-50 grid place-content-center justify-items-center gap-4 bg-[#f3f5f3] px-6">
    <Brand/><p className="max-w-[42ch] text-center text-[13px] text-muted-foreground">{failure?failure+'. Open the atlas in Edge or Chrome with hardware acceleration enabled.':stage}</p>
  </section>;
}
export function App(){
  const scene=useRef(null),overlay=useRef(null),started=useRef(false);
  const loaded=useAtlas(s=>s.loaded),ready=useAtlas(s=>s.ready);
  useEffect(()=>{if(!started.current){started.current=true;start(scene.current,overlay.current);}},[]);
  return <TooltipProvider delay={450}>
    <main aria-label="Three-dimensional railway map">
      <canvas ref={scene} id="scene" tabIndex={0} className="fixed inset-0 block size-full" aria-label="Railway map. Drag to pan, right-drag to turn, scroll to zoom."/>
      <canvas ref={overlay} aria-hidden="true" className="pointer-events-none fixed inset-0 block size-full"/>
    </main>
    {loaded&&<Page/>}
    {loaded&&<Guide/>}
    {!ready&&<Opening/>}
    <Toaster position="bottom-center"/>
  </TooltipProvider>;
}
