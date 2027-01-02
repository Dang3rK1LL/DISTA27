import {Parts} from './shapes.js';
import {along,clamp,closest,delta,mix} from './geography.js';
import {portalModel,bufferStop,tableModel} from './structures.js';
import {bridgeModel,approachModel} from './bridges.js';
import {railY,railSamples,liftAtNode,routeLift} from './levels.js';
import {nearStreet} from './crossings.js';

const steel='#525c61', metal='#879194', concrete='#b9bdbb';

// Subdivide long chords only for drawing on the relief surface.
function detailed(points,spacing){
  const result=[points[0]];
  for(let i=1;i<points.length;i++){
    const a=points[i-1],b=points[i];
    const n=Math.ceil(delta(a,b)/spacing);
    for(let j=1;j<=n;j++)result.push([mix(a[0],b[0],j/n),mix(a[1],b[1],j/n)]);
  }
  return result;
}

function platformShape(parts,opt,platform){
  if(platform.length<2)return;
  const {pts}=platform;
  const [midX,midZ,bearing]=along(platform,platform.length*.5);
  const lift=routeLift(opt,midX,midZ,bearing,5.5);
  const height=(x,z)=>opt.alt(x,z)+.93+lift;
  const top=(x,z)=>height(x,z)+.055;
  const points=detailed(pts,18);
  if(!platform.edge&&delta(pts[0],pts.at(-1))<.2&&pts.length>3){
    parts.solid(points,(x,z)=>opt.alt(x,z)-.3,height,'#868c8a','#d2d3cb');
    parts.ribbon(points,.38,top,'#f3dd9f');
  }else{
    // One mapped edge does not establish a polygon or a platform width.
    const w=platform.edge?1.15:2.6;
    parts.ribbon(points,w,height,'#d7d9d4');
    parts.ribbon(points,.24,top,'#efd487');
  }
  if(platform.edge||opt.range>1050||platform.length<60)return;
  // Illustrative benches and light columns along the platform's long axis.
  let axis=0,l=0;
  for(let i=1;i<pts.length;i++){
    const d=delta(pts[i-1],pts[i]);
    if(d>l){l=d;axis=Math.atan2(pts[i][1]-pts[i-1][1],pts[i][0]-pts[i-1][0]);}
  }
  const u=Math.cos(axis),v=Math.sin(axis);
  const a=pts.map(([x,z])=>u*x+v*z),b=pts.map(([x,z])=>-v*x+u*z);
  const low=Math.min(...a),high=Math.max(...a),w=Math.max(...b)-Math.min(...b);
  if(w>13||w<2.8||high-low<50)return;
  const x0=-v*(Math.min(...b)+w/2),z0=u*(Math.min(...b)+w/2);
  for(let i=low+16;i<=high-8;i+=34){
    const x=x0+u*i,z=z0+v*i,y=height(x,z);
    parts.block(x,y+2.7,z,.14,5.4,.14,steel,axis);
    parts.block(x,y+5.46,z,.42,.14,2.1,'#e4e6e5',axis);
    if(i>high-15)continue;
    parts.block(x+u*5,y+.36,z+v*5,2.9,.65,.82,metal,axis);
    parts.block(x+u*5,y+.7,z+v*5,3,.13,.84,'#a7815c',axis);
  }
}

function signalModel(parts,opt,signal){
  const {p:[u,v],bearing,form,direction,side}=signal;
  const angle=(bearing||0)*Math.PI/180+(direction==='backward'?Math.PI:0);
  const offset=bearing==null||!['left','right'].includes(side)?0:side==='right'?2.45:-2.45;
  const x=u-Math.sin(angle)*offset,z=v+Math.cos(angle)*offset;
  const lift=liftAtNode(opt,signal);
  const y=opt.alt(x,z)+lift+.18;
  const short=signal.kind==='shunting',h=short?1.8:5.1;
  signal.draw=[x,z,h+1+lift];
  if(form==='sign'){
    parts.block(x,y+1.6,z,.11,3.2,.11,metal,angle);
    parts.block(x,y+3.1,z,.1,.79,.64,'#e9dfbc',angle);
    signal.draw[2]=3.65+lift;return;
  }
  if(!form)return;
  parts.block(x,y+.28,z,.62,.56,.62,'#929790',angle);
  parts.block(x,y+h/2,z,.2,h,.21,'#eee9dc',angle);
  for(let i=.72;i<h-.4;i+=1.1)parts.block(x,y+i,z,.21,.53,.22,'#bb492c',angle);
  if(form==='semaphore'){
    parts.block(x,y+h,z,.17,.23,2.45,'#b13c2a',angle);
  }else{
    const lamps=short?2:3;
    parts.block(x,y+h,z,.44,.47*lamps+.28,.62,'#222c32',angle);
    for(let i=0;i<lamps;i++){
      const level=y+h+(i-(lamps-1)*.5)*.45;
      parts.rod(x,level,z,x-Math.cos(angle)*.42,level,z-Math.sin(angle)*.42,.16,'#3f4a50');
    }
  }
}

function electrification(parts,opt,rail,lo,hi) {
  const size=56;
  if(rail.service||rail.tunnel||rail.power!=='contact_line')return;
  // Place supports only in clear space, including on parallel tracks.
  // Wires follow the line through short way splits to the portal face.
  for(let d=Math.max(1,Math.ceil(lo/size))*size;d<=hi&&d<rail.length-7;d+=size){
    if(rail.deck?.[2]==='truss')break;
    const [x,z,a]=along(rail,d);
    const y=railY(opt,rail,d,x,z)+.4;
    const dx=-Math.sin(a),dz=Math.cos(a);
    const gap=rail.deck?2.27:rail.ramp?2.16:3.25;
    for(const s of [gap,-gap]){
      const rx=x+dx*s,rz=z+dz*s;
      if(opt.streets&&nearStreet(opt.streets,rx,rz,.85))continue;
      if(rail.railAbove?.some(t=>closest(t,rx,rz).dist<4.2))continue;
      if(opt.trackGrid.near(rx,rz,2.2).some(l=>l!==rail&&!l.tunnel&&closest(l,rx,rz).dist<2.2))continue;
      parts.block(x+dx*s,y+3.9,z+dz*s,.23,7.8,.26,metal,a);
      parts.block(x+dx*s*.45,y+7,z+dz*s*.45,.17,.14,gap+.45,steel,a);
      parts.rod(rx,y+5.6,rz,x+dx*s*.33,y+7,z+dz*s*.33,.07,metal);
      parts.rod(x,y+5.7,z,x,y+7,z,.055,metal);
      break;
    }
  }
  if(opt.range>=720)return;
  let previous;
  for(const [x,z,y] of railSamples(opt,rail,lo,hi,14)){
    const wire=[x,y+6.1,z];
    if(previous)parts.rod(...previous,...wire,.024,steel);
    previous=wire;
  }
}

export function railModel(geo,opt){
  const parts=new Parts(),base=new Parts();
  const near=opt.range<1800;
  const shell=geo.shell;
  if(closest(shell,opt.x,opt.z).dist<opt.detail+40){
    bridgeModel(parts,opt,shell,railSamples(opt,shell,0,shell.length,18),0,shell.length,6.86);
  }
  const local=opt.tracks.map(w=>closest(w,opt.x,opt.z)).filter(hit=>hit.dist<opt.detail+40);
  local.sort((a,b)=>a.dist-b.dist);
  let sleepers=0;
  for(const {line,m,dist} of local){
    if(line.tunnel||line.length<.05)continue;
    const half=Math.sqrt(Math.max(0,(opt.detail+40)**2-dist**2));
    const lo=Math.max(0,m-half),hi=Math.min(line.length,m+half);
    const track=railSamples(opt,line,lo,hi,near?12:30);
    const gauge=(+line.gauge|| (line.kind==='narrow_gauge'?760:1435))/1000;
    const halfGauge=clamp(gauge/2,.27,1);
    const bed=line.service?'#aaa8a1':'#9e9c96';
    const band=(width,h,shade,offset=0)=>base.ribbon(track,width,(x,z,i)=>track[i][2]+h,shade,offset);
    if(line.deck)bridgeModel(parts,opt,line,track,lo,hi,2*halfGauge+3.42);
    if(line.ramp)approachModel(parts,opt,track,2*halfGauge+2.76);
    band(2*halfGauge+2.25,.18,line.danube?'#858e8b':bed);
    band(2*halfGauge+1.46,.21,line.danube?'#757f7e':'#898781');
    const ties=opt.range<780&&dist<opt.range*.92&&sleepers<18000;
    if(ties){
      for(let d=Math.ceil(lo/.72)*.72;d<hi;d+=.72){
        const [x,z,a]=along(line,d);
        base.block(x,railY(opt,line,d,x,z)+.27,z,.258,.115,2*halfGauge+1.06,line.service?'#736f68':concrete,a);
        sleepers++;
      }
    }
    for(const s of [-1,1]){
      band(near?.23:.42,.365,'#384248',s*halfGauge);
      if(near)band(.103,.395,'#e6e8df',s*halfGauge);
    }
    if(near&&!line.cover)electrification(parts,opt,line,lo,hi);
    if(near&&line.buffers){
      if(line.buffers&1&&lo<1)bufferStop(parts,opt,line,false);
      if(line.buffers&2&&hi>line.length-1)bufferStop(parts,opt,line,true);
    }
  }
  for(const portal of geo.portals.near(opt.x,opt.z,opt.detail+35)){
    portalModel(parts,opt,portal);
    const lift=liftAtNode(opt,portal);
    // Continue the rails just inside the entrance using the actual track
    // centre lines. The rest of the tunnel belongs below the terrain.
    for(const line of portal.tunnel.lines){
      const reverse=delta(line.pts.at(-1),portal.p)<delta(line.pts[0],portal.p);
      if(delta(line.pts.at(reverse?-1:0),portal.p)>5)continue;
      const depth=Math.min(8,line.length*.45);
      const gauge=(+line.gauge|| (line.kind==='narrow_gauge'?760:1435))/1000;
      const section=[];
      for(let j=0;j<=6;j++){
        const m=depth*j/6;
        const [x,z,a]=along(line,reverse?line.length-m:m);
        section.push([x,z]);
        base.block(x,opt.alt(x,z)+lift+.26,z,.24,.1,gauge+1,'#393c3a',a);
      }
      base.ribbon(section,gauge+2.35,(x,z)=>opt.alt(x,z)+lift+.205,'#333839');
      for(const s of [-1,1])base.ribbon(section,.16,(x,z)=>opt.alt(x,z)+lift+.39,'#656e6f',s*gauge*.5);
    }
  }
  for(const table of geo.tables.near(opt.x,opt.z,opt.detail))tableModel(parts,opt,table,geo.ways);
  for(const p of geo.platforms.near(opt.x,opt.z,opt.detail))
    if(p.pts.length>1)platformShape(parts,opt,p);
  if(opt.signals)for(const s of geo.signals.near(opt.x,opt.z,opt.detail))signalModel(parts,opt,s);
  const group=parts.finish();
  group.add(base.finish(false));
  return group;
}

// A parked scale model for visual reference. It has no trip ID or live state.
// Place it only where there is enough continuous mapped track at the station.
export function displayTrack(geo,station){
  if(!station?.board.length)return;
  const choices=geo.tracks.near(...station.p,90)
    .filter(t=>t.kind==='rail'&&!t.tunnel&&!t.bridge&&t.length>=76&&(!t.gauge||t.gauge==='1435'))
    .map(t=>closest(t,...station.p))
    .filter(r=>r.dist<65);
  const score=r=>r.dist+(r.line.service?12:0)+Math.max(0,38-Math.min(r.m,r.line.length-r.m));
  choices.sort((a,b)=>score(a)-score(b));
  if(!choices.length)return;
  const {line,m}=choices[0];
  const mark=clamp(m,37,line.length-37);
  return {line,m:mark,p:along(line,mark).slice(0,2)};
}

export function trainModel(opt,token) {
  const parts=new Parts();
  const body='#e7e9e9',blue='#235376',glass='#1a2e3b',gold='#e3ac38',red='#c65034';
  for(let i=-1;i<=1;i++){
    const mid=token.m+i*22.2;
    const a=along(token.line,mid-10.9),b=along(token.line,mid+10.9);
    const [x,z]=along(token.line,mid),y=railY(opt,token.line,mid,x,z)+.4;
    const angle=Math.atan2(b[1]-a[1],b[0]-a[0]);
    const pitch=Math.atan2(railY(opt,token.line,mid+10.9,b[0],b[1])-railY(opt,token.line,mid-10.9,a[0],a[1]),21.8);
    const u=Math.cos(angle),v=Math.sin(angle);
    const box=(s,h,o,w,t,d,c)=>parts.block(x+u*s-v*o,y+h+s*Math.sin(pitch),z+v*s+u*o,w,t,d,c,angle,pitch);
    box(0,.66,0,21.4,.72,2.42,'#263039');
    box(0,1.31,0,21.72,1,2.9,blue);
    box(0,2.56,0,21.75,1.93,2.86,body);
    box(0,2.57,0,21.8,1.05,2.91,blue);
    box(0,3.63,0,21.73,.32,2.77,'#bfc9cd');
    box(0,3.83,0,21.32,.19,2.31,'#eef0ee');
    if(i<1)box(11.04,2,0,.49,2.85,2.25,'#232a30');
    for(const s of [-7.35,7.35])box(s,.51,0,3.22,.84,2.65,'#212a32');
    for(const side of [-1,1]){
      for(let j=-4;j<=4;j++){
        if(Math.abs(j)===3)continue;
        box(j*2.15,2.57,side*1.465,1.88,.8,.046,glass);
        box(j*2.15,2.87,side*1.492,1.85,.092,.03,'#718b9b');
      }
      for(const s of [-6.45,6.45]){
        box(s,2.07,side*1.468,1.6,2.48,.078,red);
        for(const leaf of [-.38,.38])box(s+leaf,2.47,side*1.52,.53,.91,.044,glass);
        box(s,2.07,side*1.53,.042,2.48,.04,'#6c372d');
      }
      box(side*5.2,3.99,0,4,.32,1.75,'#87949a');
      for(let n=0;n<6;n++)box(side*5.2-1.6+n*.6,4.18,0,.25,.06,1.44,'#606f78');
    }
    if(i){
      box(i*10.8,1.87,0,.59,2.37,2.77,gold);
      box(i*10.73,2.89,0,.56,1.31,2.58,glass);
      box(i*10.8,.8,0,.8,.41,2.62,'#3c4650');
      box(i*11.1,1.92,0,.1,.18,2.8,blue);
      for(const side of [-.88,.88])box(i*11.13,1.52,side,.13,.32,.49,'#fcf3ce');
    }else{
      box(0,4.02,0,3.7,.26,2.05,'#666f78');
      for(const side of [-.55,.55]){
        const wire=(s,h,t,k)=>parts.rod(x+s*u-side*v,y+h,z+s*v+side*u,x+t*u-side*v,y+k,z+t*v+side*u,.069,red);
        wire(-1,4.15,1.03,4.95);wire(1.03,4.95,-.22,5.65);
      }
      box(-.22,5.65,0,.16,.13,2.64,steel);
    }
  }
  return parts.finish();
}
