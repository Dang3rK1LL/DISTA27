import * as T from './three.js';
import {clamp,delta,mix,wrap} from './geography.js';
import {dispose} from './shapes.js';
import {terrain,neighbourhood} from './landscape.js';
import {townModel} from './town.js';
import {crossingModel} from './crossings.js';
import {railModel,trainModel,displayTrack} from './railway.js';
import {drawOverlay,pick} from './overlay.js';
import {routeLift} from './levels.js';

const rad=Math.PI/180;
const bands=[150,340,665,1250,2200,4000,7500,15000,33000,70000,150000,320000,650000,1200000];
const layerHeight=d=>d<4200?1:Math.min(31,Math.sqrt(d/4200)*2.1);
const defaultPose={x:0,z:0,d:340,yaw:.91,pitch:.6};

export class MapView {
  constructor(canvas,hud,geo,net){
    this.canvas=canvas;this.hud=hud;this.geo=geo;this.net=net;
    this.ctx=hud.getContext('2d');
    this.renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:false,powerPreference:'high-performance'});
    this.renderer.setClearColor(0xebeeeb);
    this.renderer.shadowMap.type=T.PCFShadowMap;
    this.renderer.shadowMap.enabled=true;
    this.camera=new T.PerspectiveCamera(38,1,.1,2000);
    this.scene=new T.Scene();
    this.pose={...defaultPose};
    this.light=new T.DirectionalLight(0xfffaf0,2.12);
    this.light.shadow.mapSize.set(2048,2048);
    this.light.shadow.normalBias=.09;
    this.light.shadow.bias=-.00015;
    this.scene.add(new T.HemisphereLight(0xf6faff,0xd1dadc,1.64),this.light,this.light.target);
    this.layers={tracks:true,tunnels:true,crossings:true,stations:true,signals:true,posts:true,buildings:true,relief:true,train:true};
    this.hits=[];this.matrix=new T.Matrix4();this.pointers=new Map();
    this.keys=new Set();this.selected=null;this.station=null;
    // The page reports how much of each edge its controls cover. The camera
    // then centres on the part of the map that is left.
    this.inset={left:0,right:0,top:0,bottom:0};this.clear=false;
    this.offset=this.lift=0;
    this.blocked=()=>false;
    this.resize();
    this.bind();
  }
  resize(){
    const w=this.canvas.clientWidth,h=this.canvas.clientHeight;
    this.w=w;this.h=h;
    this.dpr=Math.min(window.devicePixelRatio||1,2);
    this.renderer.setPixelRatio(this.dpr);
    this.renderer.setSize(w,h,false);
    this.hud.width=Math.round(w*this.dpr);this.hud.height=Math.round(h*this.dpr);
    this.ctx.setTransform(this.dpr,0,0,this.dpr,0,0);
    this.layout();
  }
  layout(inset){
    if(inset)Object.assign(this.inset,inset);
    const {left,right,top,bottom}=this.inset;
    this.offset=this.clear?0:(left-right)/2;
    this.lift=this.clear?0:(bottom-top)/2;
    this.invalidate();
  }
  options(){
    const {x,z,d}=this.pose;
    const range=bands.find(limit=>d<=limit)||bands.at(-1);
    const factor=this.layers.relief?layerHeight(range):0;
    const broad=range>=320000;
    const r=broad?545000:range*1.85;
    const center=broad?[0,0]:[x,z];
    const detail=Math.min(1700,range*1.52+90);
    const tracks=range<=7500&&this.layers.tracks?this.geo.tracks.near(...center,r):[];
    return {range,x:center[0],z:center[1],r,detail,tracks,factor,signals:this.layers.signals,
      streets:this.layers.crossings?this.geo.streets:null,raised:tracks.length?this.geo.raised:null,
      buildings:this.layers.buildings,trackGrid:this.geo.tracks,covers:tracks.filter(t=>t.cover),
      alt:(u,v)=>(this.geo.height(u,v)-100)*factor*(range>=70000?this.geo.within(u,v):1)};
  }
  updateWorld(force=false){
    const {x,z,d}=this.pose;
    const last=this.opt;
    const within=last&&(d<=last.range*1.08||last.range===bands.at(-1))&&
      (d>=last.range*.385||last.range===bands[0]);
    const centre=last&&(last.range>=320000||Math.hypot(last.x-x,last.z-z)<last.range*.42);
    if(!force&&centre&&within)return;
    const opt=this.options();
    const town=neighbourhood(this.geo,opt.x,opt.z,opt.r);
    const world=new T.Group();
    world.add(terrain(this.geo,opt,town));
    if(opt.range<=2200&&this.layers.buildings)world.add(townModel(opt,town));
    if(opt.range<=2200&&opt.streets)world.add(crossingModel(this.geo,opt));
    if(opt.range<=4000&&this.layers.tracks)world.add(railModel(this.geo,opt));
    if(this.world)dispose(this.world);
    this.scene.add(world);
    this.opt=opt;this.world=world;
    this.updateTrain();
    const sun=this.light;
    sun.castShadow=opt.range<=1250;
    const distance=Math.min(890,opt.range*1.12);
    const base=opt.alt(opt.x,opt.z);
    const shadow=sun.shadow.camera;
    Object.assign(shadow,{near:1,far:distance*7,left:-distance,right:distance,top:distance,bottom:-distance});
    shadow.updateProjectionMatrix();
    sun.position.set(opt.x+distance*1.65,base+distance*2.63,opt.z-distance);
    sun.target.position.set(opt.x,base,opt.z);
    this.renderer.shadowMap.autoUpdate=false;
    this.renderer.shadowMap.needsUpdate=true;
  }
  updateTrain(){
    if(this.model)dispose(this.model);
    this.model=this.token=null;
    if(this.opt?.range<=2200&&this.layers.train&&this.layers.tracks&&this.station&&!this.station.street){
      const token=displayTrack(this.geo,this.station);
      if(token&&delta(token.p,[this.opt.x,this.opt.z])<this.opt.detail){
        this.token=token;
        this.model=trainModel(this.opt,token);
        this.scene.add(this.model);
      }
    }
    this.renderer.shadowMap.needsUpdate=true;
    this.invalidate();
  }
  focusStation(s){
    this.station=s;
    this.updateTrain();
  }
  setLayer(k,value){
    this.layers[k]=value;
    if(['relief','tracks','buildings','signals','crossings'].includes(k))this.updateWorld(true);
    if(k==='train')this.updateTrain();
    this.invalidate();
  }
  jump(point,d=380,yaw=.9,pitch=.65,animate=true){
    const [x,z]=point;
    const target={x,z,d,yaw,pitch};
    this.bound(target);
    this.flight=null;
    if(animate&&this.opt&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
      const from={...this.pose};
      if(delta([from.x,from.z],point)<Math.max(d,from.d)*1.15 && Math.abs(Math.log(d/from.d))<1.6){
        target.yaw=from.yaw+wrap(yaw-from.yaw);
        this.flight={from,target,start:performance.now()};
      }else{
        this.pose=target;
        this.canvas.animate([{opacity:.34},{opacity:1}],{duration:380,easing:'ease-out'});
      }
    }else this.pose=target;
    this.invalidate();
  }
  frame(pts){
    const x=pts.map(p=>p[0]),z=pts.map(p=>p[1]);
    const a=Math.min(...x),b=Math.max(...x),c=Math.min(...z),d=Math.max(...z);
    const {left,right,top,bottom}=this.clear?{left:0,right:0,top:0,bottom:0}:this.inset;
    const width=Math.max(200,this.w-left-right-125),height=Math.max(220,this.h-top-bottom-124);
    const range=1.66*this.h*Math.max((b-a)/width,(d-c)/height);
    this.jump([(a+b)/2,(c+d)/2],Math.max(range,625),0,1.285);
  }
  bound(p){
    p.d=clamp(p.d,28,2800000);
    p.x=clamp(p.x,-269500,261000);
    p.z=clamp(p.z,-158000,166000);
    p.pitch=clamp(p.pitch,Math.max(.29,Math.min(1.05,p.d/540000)),Math.PI/2-.001);
  }
  move(dx,dz){
    const p=this.pose,c=Math.cos(p.yaw),s=Math.sin(p.yaw);
    p.x+=dx*c+dz*s;
    p.z+=dz*c-dx*s;
    this.bound(p);
  }
  groundAt(px,py,height=0,absolute=false){
    const ndc=new T.Vector2(px/this.w*2-1,1-py/this.h*2);
    const ray=new T.Raycaster();
    ray.setFromCamera(ndc,this.camera);
    const dest=new T.Vector3(),plane=new T.Plane(new T.Vector3(0,1,0));
    let y=absolute?height:this.opt.alt(this.pose.x,this.pose.z)+height;
    for(let i=0;i<(absolute?1:4);i++){
      plane.constant=-y;
      if(!ray.ray.intersectPlane(plane,dest))return null;
      y=this.opt.alt(dest.x,dest.z)+height;
    }
    return [dest.x,dest.z];
  }
  zoom(factor,pixel){
    this.flight=null;
    const p=this.pose,next=clamp(p.d*factor,28,2800000);
    if(pixel&&this.opt){
      const anchor=this.groundAt(...pixel);
      if(anchor){
        p.x=mix(anchor[0],p.x,next/p.d);p.z=mix(anchor[1],p.z,next/p.d);
      }
    }
    p.d=next;
    this.bound(p);this.invalidate();
  }
  draw(){
    const p=this.pose;
    this.bound(p);this.updateWorld();
    const bearing=this.cursor?.[2];
    const raised=p.d<440?routeLift(this.opt,p.x,p.z,bearing,3):0;
    const targetY=this.opt.alt(p.x,p.z)+raised*clamp((440-p.d)/330,0,1);
    const dist=p.d,cam=this.camera;
    cam.aspect=this.w/this.h;
    cam.near=Math.max(.08,dist*.002);
    cam.far=dist*5.2+100;
    cam.position.set(p.x+Math.sin(p.yaw)*Math.cos(p.pitch)*dist,
      targetY+Math.sin(p.pitch)*dist,p.z+Math.cos(p.yaw)*Math.cos(p.pitch)*dist);
    cam.lookAt(p.x,targetY,p.z);
    cam.setViewOffset(this.w,this.h,-this.offset,this.lift,this.w,this.h);
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld();
    this.matrix.multiplyMatrices(cam.projectionMatrix,cam.matrixWorldInverse);
    this.scene.fog=new T.Fog(0xe5e9e7,dist*(dist>15000?1.12:.9),dist*2.28+60);
    this.renderer.render(this.scene,this.camera);
    this.metres=.688655*dist/this.h;
    this.hits=[];
    drawOverlay(this);
    this.onframe?.();
  }
  screen(x,z,height=0){
    const m=this.matrix.elements,y=this.opt.alt(x,z)+height;
    const w=x*m[3]+y*m[7]+z*m[11]+m[15];
    if(w<.1)return [-1e6,-1e6,-1];
    return [(1+(x*m[0]+y*m[4]+z*m[8]+m[12])/w)*this.w*.5,
            (1-(x*m[1]+y*m[5]+z*m[9]+m[13])/w)*this.h*.5,w];
  }
  invalidate(){
    if(this.request)return;
    this.request=requestAnimationFrame(stamp=>{
      this.request=0;
      const dt=clamp((stamp-(this.last||stamp))/1000,.008,.06);
      this.last=stamp;
      if(this.flight){
        const {from,target,start}=this.flight;
        const u=clamp((stamp-start)/430,0,1),t=u*u*(3-2*u);
        for(const k in from)this.pose[k]=mix(from[k],target[k],t);
        if(u>=1)this.flight=null;
      }
      if(this.keys.size){
        const p=this.pose;
        const step=(a,b)=>+this.keys.has(a)-this.keys.has(b);
        p.yaw+=step('q','e')*1.5*dt;
        p.pitch+=step('r','f')*dt;
        const stride=p.d*dt*(this.keys.has('shift')?1:.42);
        this.move(step('d','a')*stride,step('s','w')*stride);
      }
      this.draw();
      if(this.flight||this.keys.size)this.invalidate();
    });
  }
  bind(){
    const el=this.canvas;
    window.addEventListener('resize',()=>this.resize());
    window.addEventListener('blur',()=>{this.keys.clear();this.pointers.clear();el.classList.remove('drag');});
    el.oncontextmenu=e=>e.preventDefault();
    el.addEventListener('wheel',e=>{
      e.preventDefault();
      const f=clamp(e.deltaY*(e.deltaMode===1?20:1),-170,170);
      this.zoom(Math.exp(f*.00195),[e.clientX,e.clientY]);
    },{passive:false});
    el.onpointerdown=e=>{
      this.flight=null;
      el.setPointerCapture(e.pointerId);
      this.pointers.set(e.pointerId,[e.clientX,e.clientY]);
      this.down=this.pointers.size===1?[e.clientX,e.clientY]:null;
      this.turn=e.button===2||e.shiftKey;
      this.onhover?.(null);
    };
    el.onpointermove=e=>{
      const to=[e.clientX,e.clientY],from=this.pointers.get(e.pointerId);
      if(!from){
        if(!this.pointers.size&&e.pointerType!=='touch'){
          const item=pick(this,...to);
          el.classList.toggle('point',!!item);
          this.onhover?.(item,...to);
        }
        return;
      }
      this.pointers.set(e.pointerId,to);
      if(this.down&&delta(to,this.down)<3)return;
      this.down=null;
      el.classList.add('drag');
      const p=this.pose,dx=to[0]-from[0],dy=to[1]-from[1];
      if(this.pointers.size===2){
        const other=[...this.pointers].find(([id])=>id!==e.pointerId)[1];
        const d=delta(other,to),prev=delta(other,from);
        if(d>10&&prev>10){
          p.d*=prev/d;
          p.yaw+=wrap(Math.atan2(to[1]-other[1],to[0]-other[0])-Math.atan2(from[1]-other[1],from[0]-other[0]));
        }
      }else if(this.turn){
        p.yaw-=dx*.006;
        p.pitch+=dy*.005;
      }else{
        this.move(-dx*this.metres,-dy*this.metres/Math.sin(p.pitch));
      }
      this.bound(p);this.invalidate();
    };
    el.onpointerup=e=>{
      if(this.down&&e.button===0&&!this.turn)this.onpick?.(pick(this,e.clientX,e.clientY));
      this.down=null;
      this.pointers.delete(e.pointerId);
      el.classList.remove('drag');
    };
    el.onpointercancel=el.onlostpointercapture=e=>{
      this.pointers.delete(e.pointerId);this.down=null;el.classList.remove('drag');
    };
    el.ondblclick=e=>this.zoom(.5,[e.clientX,e.clientY]);
    window.addEventListener('keydown',e=>{
      if(e.target.closest?.('input,select,textarea,[role=dialog]')||e.ctrlKey||e.metaKey||e.altKey||this.blocked())return;
      const k=e.key.toLowerCase();
      if('wasdqerf'.includes(k)&&k.length===1){
        this.flight=null;this.keys.add(k);if(e.shiftKey)this.keys.add('shift');this.invalidate();
      }
    });
    window.addEventListener('keyup',e=>this.keys.delete(e.key.toLowerCase()));
  }
}
