import {clamp,delta,onLink} from './geography.js';

const graphite='#242e31',vermilion='#c7482a';
export const chainage=value=>Math.floor(value/100)+'+'+String(value%100).padStart(2,'0');
export const displayName=s=>s.name.replace(/^Budapest-/,'');
export const signalTitle=s=>(s.kind==='unspecified'?'Signal point':s.kind.replaceAll('_',' '))+(s.ref?' · '+s.ref:'');

function dot(c,x,y,r,color,outline,width=1) {
  c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fillStyle=color;c.fill();
  if(outline){c.strokeStyle=outline;c.lineWidth=width;c.stroke();}
}

function badge(c,x,y,text,selected,mono=false) {
  const size=mono?11:selected?14:12;
  const h=mono?23:selected?33:26;
  c.font=mono?'500 11px "Plex Mono",monospace':'600 '+size+'px "Plex Sans",sans-serif';
  const w=Math.ceil(c.measureText(text).width)+(selected?29:19);
  const x0=Math.round(x-w/2),y0=Math.round(y-h);
  c.save();
  c.shadowColor='rgba(28,38,36,.18)';c.shadowBlur=9;c.shadowOffsetY=3;
  c.fillStyle=selected?graphite:'#fffffff7';
  c.beginPath();c.roundRect(x0,y0,w,h,mono?5:7);c.fill();
  c.restore();
  c.fillStyle=selected?'white':graphite;
  c.textAlign='center';c.textBaseline='middle';
  c.fillText(text,x0+w/2,y0+h/2+.5);
  return [x0-3,y0-4,x0+w+3,y0+h+4];
}

function stationName(s){
  if(s.name==='Budapest-Kelenföld')return 'Kelenföld';
  return s.name.replace(/^Budapest-/,'');
}

function mark(v,item,p,text,selected,mono=false){
  const c=v.ctx;
  const [x,y]=p;
  const end=y-(selected?41:mono?22:14);
  c.strokeStyle=selected?graphite:'#66726e';c.lineWidth=selected?1.6:1;
  c.beginPath();c.moveTo(x,y);c.lineTo(x,end);c.stroke();
  if(selected)dot(c,x,y,11,'#ffffff6b');
  dot(c,x,y,selected?6:3.5,selected?vermilion:graphite,'white',selected?2.5:1.4);
  const box=badge(c,x,end,text,selected,mono);
  v.hits.push({item,x,y,box,r:12});
  return box;
}

const visible=(v,x,y,depth)=>depth>0&&x>0&&x<v.w&&y>0&&y<v.h;
const overlaps=(a,b)=>a[2]>=b[0]&&a[0]<=b[2]&&a[3]>=b[1]&&a[1]<=b[3];

function trace(v,items,ink,width,outline=false,dash=[]){
  const c=v.ctx;
  c.beginPath();
  for(const l of items){
    let pen=false;
    for(const [x,z] of l.pts){
      const [a,b,d]=v.screen(x,z);
      if(d<1||d>v.pose.d*2.35){pen=false;continue;}
      if(pen)c.lineTo(a,b);else c.moveTo(a,b);
      pen=true;
    }
  }
  c.setLineDash(dash);
  if(outline){
    c.strokeStyle='rgba(252,253,251,.9)';c.lineWidth=width+2.7;c.stroke();
  }
  c.strokeStyle=ink;c.lineWidth=width;c.stroke();
  c.setLineDash([]);
}

function routes(v){
  const {net,pose:p}=v,d=p.d;
  const route=v.path,selection=v.selected;
  if(d>3300&&v.layers.tracks){
    const paths=net.links.near(p.x,p.z,d*2.3);
    const wide=d>150000;
    const alpha=route?.48:1;
    v.ctx.globalAlpha=alpha;
    for(const tracks of [1,2]){
      const group=paths.filter(l=>l.tracks===tracks&&l.evidence==='osm');
      const width=wide?(tracks===2?1.75:1.05):(tracks===2?2.7:1.7);
      trace(v,group,tracks===2?'#394649':'#697673',width,!wide);
    }
    trace(v,paths.filter(l=>l.evidence!=='osm'),'#777976',1.8,true,[4,4]);
    v.ctx.globalAlpha=1;
  }
  if(selection?.type==='link'||selection?.type==='post'){
    const l=selection.type==='link'?selection:selection.link;
    const span=l.span;
    if(v.layers.posts)trace(v,span.links,'#35434694',3,true);
    trace(v,[l],vermilion,3.8,true,l.evidence==='osm'?[]:[6,5]);
  }
  if(route){
    const lines=route.legs.map(r=>r.l);
    trace(v,lines.filter(l=>l.evidence==='osm'),vermilion,4.1,true);
    trace(v,lines.filter(l=>l.evidence!=='osm'),vermilion,3.6,true,[8,5]);
  }
}

function trackMarkers(v,occupied){
  const {ctx:c,pose:p}=v,sel=v.selected;
  const signalPoints=[];
  if(v.layers.signals&&p.d<6900)for(const s of v.geo.signals.near(p.x,p.z,p.d*2)){
    if(!s.form&&p.d>550&&s!==sel)continue;
    if((s.form==='sign'||s.kind==='shunting')&&p.d>1600&&s!==sel)continue;
    const [x,z,h]=s.draw||[s.p[0],s.p[1],1];
    const pt=v.screen(x,z,h+1.5);
    const [a,b,d]=pt;
    if(!visible(v,...pt)||d>p.d*1.72)continue;
    signalPoints.push({s,pt});
  }
  signalPoints.sort((a,b)=>a.pt[2]-b.pt[2]);
  for(const {s,pt:[x,y,d]} of signalPoints){
    if(s===sel)continue;
    if(s.form==='light'||s.form==='semaphore'){
      const h=p.d>1600?9:13;
      c.beginPath();c.roundRect(x-h*.29,y-h,h*.58,h,h*.29);
      c.fillStyle='#374340';c.strokeStyle='#ffffffed';c.lineWidth=1.35;c.fill();c.stroke();
      dot(c,x,y-h*.65,h*.105,'#d9e1d9');dot(c,x,y-h*.34,h*.105,'#d9e1d9');
    }else dot(c,x,y,2.4,'#7c8079','#fff');
    const hit={item:s,x,y:y-5,r:9};
    const box=[x-20,y-43,x+20,y-14];
    if(s.ref&&s.form&&p.d<625&&d<p.d*1.4&&occupied.length<13&&
       !occupied.some(b=>overlaps(box,b))){
      hit.box=badge(c,x,y-16,s.ref,false,true);occupied.push(hit.box);
    }
    v.hits.push(hit);
  }
  if(v.layers.posts&&p.d<52000)for(const m of v.net.posts.near(p.x,p.z,p.d*2)){
    if(m===sel)continue;
    const [x,y,d]=v.screen(...m.p.slice(0,2));
    if(!visible(v,x,y,d)||d>p.d*1.65)continue;
    const r=p.d<11000?5.4:3;
    c.save();c.translate(x,y);c.rotate(Math.PI/4);
    c.fillStyle='#fff9ef';c.strokeStyle='#ad6934';c.lineWidth=1.75;
    c.fillRect(-r,-r,r*2,r*2);c.strokeRect(-r,-r,r*2,r*2);c.restore();
    const hit={item:m,x,y,r:11};
    const box=[x-36,y-52,x+36,y];
    if(p.d<12500&&!occupied.some(b=>overlaps(box,b))){
      hit.box=badge(c,x,y-13,chainage(m.chain),false,true);occupied.push(hit.box);
    }
    v.hits.push(hit);
  }
  if(sel?.type==='signal'||sel?.type==='post'){
    const pt=sel.type==='post'?v.screen(sel.p[0],sel.p[1]):v.screen(...(sel.draw||sel.p));
    if(visible(v,...pt))occupied.push(mark(v,sel,pt,sel.type==='signal'?signalTitle(sel):chainage(sel.chain),true,true));
  }
}

function placeMarkers(v,occupied){
  const {ctx:c,pose:p}=v;
  const focus=v.selected?.type==='station'?v.selected:null;
  if(!v.layers.stations&&!v.path&&!focus)return;
  const called=new Set(v.path?.calls.map(q=>q.s));
  const places=[];
  for(const s of v.net.places){
    if(!v.layers.stations&&s!==focus&&!called.has(s))continue;
    if(v.path&&!called.has(s)&&p.d>6800&&s!==focus)continue;
    if(!s.board.length&&p.d>26000&&s!==focus)continue;
    if(Math.abs(s.p[0]-p.x)>p.d*2.5||Math.abs(s.p[1]-p.z)>p.d*2.5)continue;
    const pt=v.screen(...s.p,.7);
    if(!visible(v,...pt)||pt[2]>p.d*1.85)continue;
    places.push({s,pt});
  }
  // National labels are ranked by published calls, while spacing on
  // screen leaves small stations reachable on every zoomed-in view.
  const dense=p.d>80000;
  for(const {s,pt:[x,y]} of places){
    if(s===focus)continue;
    const call=called.has(s);
    if(!dense||call||s.board.length>65)dot(c,x,y,call?4:dense?2.15:3.3,call?'#fff':graphite,call?vermilion:'#f6f7f5',call?2:1.2);
    v.hits.push({item:s,x,y,r:dense&&!call?4:9});
  }
  const main=places.find(({s})=>s===focus);
  if(main){
    const pos=main.pt;
    occupied.push(mark(v,main.s,pos,stationName(main.s),true));
  }
  places.sort((a,b)=>Number(called.has(b.s))-Number(called.has(a.s)));
  for(const {s,pt} of places){
    if(s===focus)continue;
    const [x,y]=pt;
    if(dense&&!called.has(s)&&s.board.length<35)continue;
    const name=stationName(s);
    const r=name.length*3.65+18;
    const box=[x-r,y-48,x+r,y+5];
    if(y<100||y>v.h-64||x<r||x>v.w-r||occupied.some(q=>overlaps(q,box)))continue;
    if(dense){
      const text=name.includes('Keleti')?'Budapest':name;
      if(s.name.startsWith('Budapest-')&&!s.name.includes('Keleti')&&!called.has(s))continue;
      c.font='600 13px "Plex Sans", sans-serif';
      c.lineWidth=3.5;c.strokeStyle='#f0f3f0';c.textAlign='center';c.textBaseline='middle';
      c.strokeText(text,x,y-12);c.fillStyle='#263033';c.fillText(text,x,y-12);
      v.hits.push({item:s,x,y,r:8,box:[x-r,y-23,x+r,y]});
    }else mark(v,s,pt,name,false);
    occupied.push(box);
    if(occupied.length>=Math.max(7,v.w/82))break;
  }
}

export function drawOverlay(v){
  const c=v.ctx;
  c.clearRect(0,0,v.w,v.h);
  c.lineCap=c.lineJoin='round';
  const occupied=[];
  routes(v);
  placeMarkers(v,occupied);
  trackMarkers(v,occupied);
  if(v.cursor){
    const [x,y]=v.screen(...v.cursor.slice(0,2));
    dot(c,x,y,10,'#c7482a2a');dot(c,x,y,5.6,vermilion,'white',2.4);
  }
}

export function pick(v,x,y){
  let nearest=null,best=Infinity;
  for(const hit of v.hits){
    const {box:b}=hit;
    if(b&&x>=b[0]&&x<=b[2]&&y>=b[1]&&y<=b[3])return hit.item;
    const dist=Math.hypot(x-hit.x,y-hit.y);
    if(dist<hit.r&&dist<best){nearest=hit.item;best=dist;}
  }
  if(nearest)return nearest;
  if(!v.layers.tracks||!v.opt)return null;
  const where=v.groundAt(x,y);
  if(!where)return null;
  const radius=v.metres*14/Math.sin(v.pose.pitch);
  for(const l of v.net.links.near(...where,radius)){
    const pts=l.pts;
    let a=v.screen(...pts[0]);
    for(let i=1;i<pts.length;i++){
      const b=v.screen(...pts[i]);
      if(a[2]>0&&b[2]>0){
        const dx=b[0]-a[0],dz=b[1]-a[1];
        const f=clamp(((x-a[0])*dx+(y-a[1])*dz)/(dx*dx+dz*dz||1),0,1);
        const dist=Math.hypot(x-a[0]-f*dx,y-a[1]-f*dz);
        if(dist<8&&dist<best){best=dist;nearest=l;}
      }
      a=b;
    }
  }
  return nearest;
}
