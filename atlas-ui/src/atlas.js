// Selection, history and camera moves for the whole page. Components read
// this store and call these functions. Nothing here runs a train.
import {flushSync} from 'react-dom';
import {create} from 'zustand';
import {toast} from 'sonner';
import {along,atDistance,clamp,geography,network,offline,pair,schedule,tripPath} from '@map/geography.js';
import {MapView} from '@map/view.js';
import {atPoint,evidence,stepAt} from '@map/route.js';

export {offline};
export const dateRange=['2025-12-01','2026-09-27'];
export const spots=[
  {id:'hu',name:'Hungary'},
  {id:'3639',name:'Déli',view:[254,.94,.55]},
  {id:'3640',name:'Kelenföld',view:[432,-.87,.64]},
  {id:'3644',name:'Bicske',view:[13200,-.39,.66]},
  {id:'3393',name:'Balaton',view:[1870,2.77,.5]},
  {id:'298',name:'Danube Bend',view:[6700,-.7,.64]}
];

// The view and the network are large mutable objects. They live outside
// the store and components reach them through this record.
export const map={view:null,net:null,geo:null};
export const useAtlas=create(()=>({
  ready:false,failure:'',stage:'Opening the railway map…',
  day:'',active:null,call:null,tab:'departures',clock:7*3600+30*60,spot:'',reverse:false,
  path:null,marks:null,samples:[],metres:0,mode:'stops',follow:false,
  depth:0,selection:0,scroll:null,
  query:null,lastQuery:null,search:false,dialog:null,clear:false,layers:{}
}));
export const useTip=create(()=>({item:null,x:0,y:0}));
const get=useAtlas.getState,set=useAtlas.setState;
const history=[];
const frames=new Set();
export function onFrame(listener){
  frames.add(listener);
  if(map.view?.opt)listener(map.view);
  return ()=>frames.delete(listener);
}
// The panels must be measured before the camera frames the selection.
const commit=state=>flushSync(()=>set(state));
const hideTip=()=>useTip.setState({item:null});
export const place=id=>map.net.stations.get(id).name;

export function sectionPath(l,backward){
  const a=backward?l.b:l.a,b=backward?l.a:l.b;
  return {legs:[{l,rev:backward,start:0,end:l.metres}],total:l.metres,
    calls:[{s:map.net.stations.get(a),at:0},{s:map.net.stations.get(b),at:l.metres}]};
}
function profileOf(path,metres){
  const marks=evidence(path),n=clamp(Math.round(path.total/80),40,1100);
  const samples=Array.from({length:n+1},(_,i)=>{
    const {p}=atDistance(path,path.total*i/n);
    return map.geo.height(p[0],p[1]);
  });
  const mode=path.t?'stops':marks.grades.length?'grades':marks.posts.length?'posts':'stops';
  return {path,marks,samples,mode,follow:false,metres};
}

function select(item,{call=null,...rest}={}){
  const {view,net}=map;
  const state={active:item,call,path:null,marks:null,samples:[],follow:false,search:false,
    scroll:null,depth:history.length,selection:get().selection+1,...rest};
  if(item?.type==='trip'){
    const path=tripPath(net,item);
    Object.assign(state,profileOf(path,path.calls.find(c=>c.i===call)?.at||0));
  }else if(item?.type==='link'){
    const path=sectionPath(item,rest.reverse??get().reverse);
    Object.assign(state,profileOf(path,Math.round(path.total*.5)));
  }
  view.selected=item?.type==='journey'?null:item;
  view.path=item?.type==='trip'?state.path:null;
  view.cursor=null;
  commit(state);
  // Searching for a journey leaves the station and its scale train in view.
  if(item?.type!=='journey')view.focusStation(item?.type==='station'?item:null);
  if(state.path)move(state.metres);
  else view.invalidate();
}

// Distance cursor on a train or a link, independent of clock time.
export function pointAt(){
  const {path,marks,metres}=get();
  const {leg,p}=atDistance(path,metres);
  return {leg,p,...atPoint(path,marks,leg,metres)};
}
export function move(m,{focus=false,animate=false}={}){
  const {path}=get();
  if(!path)return;
  const metres=clamp(Math.round(m),0,path.total);
  set({metres});
  const {p}=atDistance(path,metres),{view}=map;
  view.cursor=p;
  if(focus){
    const yaw=Math.atan2(-Math.cos(p[2]),-Math.sin(p[2]))+.46;
    view.jump(p,animate?335:clamp(view.pose.d,95,1900),yaw,.51,animate);
  }else view.invalidate();
}
export function neighbour(direction){
  const {marks,mode,metres}=get();
  return marks&&stepAt(marks[mode],metres,direction);
}
export function step(direction){
  const mark=neighbour(direction);
  if(mark)move(mark.at,{focus:true,animate:true});
}
export const setMode=mode=>set({mode});
export function track(follow){
  set({follow});
  if(follow)move(get().metres,{focus:true,animate:true});
}

function remember(){
  const s=get();
  if(!s.active)return;
  history.push({active:s.active,call:s.call,tab:s.tab,spot:s.spot,reverse:s.reverse,metres:s.metres,
    mode:s.mode,follow:s.follow,pose:{...map.view.pose},
    scroll:document.querySelector('[data-panel-scroll]')?.scrollTop??0});
  if(history.length>12)history.shift();
}
export function back(){
  const saved=history.pop();
  if(!saved)return close();
  const {active,call,tab,spot,reverse,scroll,pose}=saved;
  select(active,{call,tab,spot,reverse,scroll});
  if(get().path){
    set({mode:saved.mode,follow:saved.follow});
    move(saved.metres);
  }
  map.view.jump([pose.x,pose.z],pose.d,pose.yaw,pose.pitch);
}
export function close(){
  history.length=0;
  select(null,{spot:''});
}
function openLink(l,origin,rest){
  select(l,{...rest,reverse:origin===l.b});
  map.view.frame(l.pts);
}

export function centre(){
  const {view,geo}=map,{active:a,path}=get();
  if(!a||a.type==='journey')return view.frame(geo.border);
  if(path){
    view.frame(path.legs.flatMap(leg=>leg.l.pts));
    set({follow:false});return;
  }
  const spot=spots.find(s=>s.id===a.id&&s.id!=='3644');
  switch(a.type){
    case 'overpass':return view.jump(a.p,Math.max(114,a.length*1.72),Math.PI-along(a,a.length*.5)[2]+.36,.49);
    case 'crossing':return view.jump(a.p,65,.4,.69);
    case 'table':return view.jump(a.p,Math.max(88,a.size*2.35),.9,.8);
    case 'tunnel':case 'platform':case 'rail':return view.frame(a.pts);
    case 'station':return spot?view.jump(a.p,...spot.view):view.jump(a.p,410,.86,.61);
    case 'post':return view.jump(a.p,490,.64,.65);
    default:return view.jump(a.p,123,.56,.47);
  }
}
export function inspect(item,call=null){
  hideTip();
  const portal=item?.type==='portal';
  if(portal)item=item.tunnel;
  const {active}=get();
  if(!item||item===active){set({search:false});return;}
  if(item.type==='overpass'&&!map.view.layers.crossings)setLayer('crossings',true);
  remember();
  const spot=item.type==='station'?item.id:'';
  if(item.type==='link')return openLink(item,active?.type==='station'?active.id:null,{spot});
  const arrivalsOnly=item.type==='station'&&item.board.length&&!item.board.some(q=>!q.terminal);
  select(item,{call,spot,tab:arrivalsOnly?'arrivals':'departures'});
  if(!portal&&item.type!=='rail'&&item.type!=='platform')centre();
}
export function gotoSpot(id,animate=true){
  const spot=spots.find(s=>s.id===id),{net,view,geo}=map;
  if(!spot)return;
  hideTip();history.length=0;
  if(id==='hu'){select(null,{spot:id});view.frame(geo.border);return;}
  const slope=net.edges.get(pair('3644','3645'));
  if(id==='3644'&&slope)return openLink(slope,id,{spot:id});
  const s=net.stations.get(id);
  select(s,{spot:id,tab:'departures'});
  view.jump(s.p,...spot.view,animate);
}
export function reverseLink(){
  const {active,metres,follow,mode,reverse}=get();
  select(active,{reverse:!reverse});
  set({mode});
  move(active.metres-metres);
  if(follow)track(true);
}
// Open the point named above the profile.
export function openPoint(){
  const {active,mode,metres}=get(),{leg,call,post}=pointAt();
  const item=post&&mode==='posts'?post.item:call?.s||leg.l;
  if(item.type==='link')openSection(leg,metres);else inspect(item);
}
export function openSection(leg=pointAt().leg,metres=get().metres){
  if(leg.l===get().active){
    document.querySelector('[data-panel-scroll]')?.scrollTo({top:0,behavior:'smooth'});return;
  }
  if(leg.l.street)return;
  remember();
  openLink(leg.l,leg.rev?leg.l.b:leg.l.a,{spot:''});
  move(metres-leg.start);
}
export function findDirect(){
  const {active,clock,lastQuery}=get();
  if(active?.type==='journey')return;
  const origin=active?.type==='station'&&active.board.length?active.id:null;
  const query=origin?{from:origin,to:lastQuery?.from===origin?lastQuery.to:null,after:clock}:
    lastQuery||{from:null,to:null,after:clock};
  hideTip();remember();
  set({query});
  select({type:'journey'},{spot:''});
}
export function openResult({t,i,j}){
  set({lastQuery:get().query});
  inspect({...t,range:[i,j]},i);
}
export const wholeTrain=()=>{
  const {active}=get();
  inspect(map.net.data.trains[active.id],active.range[0]);
};

export function setLayer(key,value){
  map.view.setLayer(key,value);
  set({layers:{...map.view.layers}});
}
export function setClear(clear){
  commit({clear,search:false});
  map.view.clear=clear;map.view.layout();
  if(clear)toast('Controls hidden. Press H or Esc to show them.',{id:'clear'});
  else toast.dismiss('clear');
}
export const zoom=factor=>map.view.zoom(factor);
export function tilt(){
  const p=map.view.pose;
  map.view.jump([p.x,p.z],p.d,p.yaw,p.pitch>1.3?.54:p.pitch<.75?1.06:1.55);
}
export function north(){
  const p=map.view.pose;
  map.view.jump([p.x,p.z],p.d,0,p.pitch);
}
export const closeup=()=>{
  const {active}=get();
  map.view.jump(active.p,51,((active.bearing||0)+60)*Math.PI/180,.32);
};
export async function fullscreen(){
  try{
    if(document.fullscreenElement)await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  }catch{toast('Use the full-screen shortcut of your browser.');}
}

export async function loadDay(day){
  const data=await schedule(day);
  const {active}=get(),last=active?.type==='station'?active.id:'';
  map.net=map.view.net=network(data);
  history.length=0;
  set({day:data.day,query:null,lastQuery:null});
  select(map.net.stations.get(last)||null,{spot:spots.some(s=>s.id===last)?last:'',tab:'departures'});
}

// An open menu or dialog handles its own keys.
const popup=()=>document.querySelector('[role=dialog][data-open],[role=listbox][data-open],[data-slot=combobox-content][data-open],[data-slot=select-content][data-open]');
function shortcuts(e){
  if(e.altKey||e.ctrlKey||e.metaKey||!get().ready||popup())return;
  const key=e.key.toLowerCase();
  if(e.key==='Escape'){
    const {search,clear}=get();
    if(search){set({search:false});document.activeElement?.blur();}
    else if(clear)setClear(false);
    else back();
    return;
  }
  if(e.target.closest?.('input,textarea,[role=combobox]')&&e.target.type!=='range')return;
  if(key==='/'){e.preventDefault();if(get().clear)setClear(false);document.querySelector('[cmdk-input]').focus();}
  else if(key==='[')step(-1);
  else if(key===']')step(1);
  else if(key==='?')set({dialog:'guide'});
  else if(key==='h')setClear(!get().clear);
  else if(key==='+'||key==='=')zoom(.62);
  else if(key==='-')zoom(1.63);
}

export async function start(canvas,overlay){
  try{
    const day=new URLSearchParams(location.search).get('day')||'';
    const [geo,data]=await Promise.all([geography(),schedule(day)]);
    set({stage:'Building the station view…'});
    const net=network(data),view=new MapView(canvas,overlay,geo,net);
    Object.assign(map,{geo,net,view});
    view.onframe=()=>{for(const listener of frames)listener(view);};
    view.onpick=item=>inspect(item);
    view.onhover=(item,x,y)=>useTip.setState(item&&item!==get().active?{item,x,y}:{item:null});
    view.blocked=()=>get().dialog!=null;
    commit({day:data.day,layers:{...view.layers},loaded:true});
    window.addEventListener('keydown',shortcuts,true);
    gotoSpot(net.stations.has('3639')?'3639':'hu',false);
    view.draw();
    await document.fonts.ready;
    view.invalidate();
    set({ready:true});
  }catch(error){
    console.error(error);
    set({failure:error.message});
  }
}
