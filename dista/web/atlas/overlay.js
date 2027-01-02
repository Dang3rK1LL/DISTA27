import {clamp,closest,mix,inside} from './geography.js';
import {levelY,liftAtNode,railY,routeLift} from './levels.js';
import {chainage} from './route.js';

const graphite='#242e31',vermilion='#c7482a';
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
  const {x,z,d}=v.pose,r=3*d;
  c.beginPath();
  for(const l of items){
    if(l.street)continue;
    const [west,north,east,south]=l.box;
    if(east<x-r||west>x+r||south<z-r||north>z+r)continue;
    let pen=false;
    for(let i=1;i<l.pts.length;i++){
      const [u,w]=l.pts[i-1],[e,s]=l.pts[i];
      if(Math.max(u,e)<x-r||Math.min(u,e)>x+r||Math.max(w,s)<z-r||Math.min(w,s)>z+r){
        pen=false;continue;
      }
      // On a very straight section both endpoints can be outside the camera.
      // Sample the drawing between them without changing the route itself.
      const step=d>2200?d*.16:Math.min(14,d*.16);
      const n=d>3500?1:clamp(Math.ceil((l.at[i]-l.at[i-1])/step),1,512);
      const angle=Math.atan2(s-w,e-u);
      for(let j=pen?1:0;j<=n;j++){
        const px=mix(u,e,j/n),pz=mix(w,s,j/n);
        const lift=l.type==='rail'&&v.opt.range<=4000?
          railY(v.opt,l,mix(l.at[i-1],l.at[i],j/n),px,pz)-v.opt.alt(px,pz):
          l.evidence==='osm'?routeLift(v.opt,px,pz,angle):0;
        const [a,b,depth]=v.screen(px,pz,.48+lift);
        if(depth<1||depth>d*2.35){pen=false;continue;}
        if(pen)c.lineTo(a,b);else c.moveTo(a,b);
        pen=true;
      }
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
  if(['rail','platform','table'].includes(selection?.type))trace(v,[selection],vermilion,3.8,true);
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

function tunnels(v,occupied){
  if(!v.layers.tracks||!v.layers.tunnels)return;
  const {ctx:c,pose:p}=v;
  if(p.d>24000)return;
  for(const t of v.geo.tunnels.near(p.x,p.z,p.d*2)){
    const selected=t===v.selected;
    if(!selected&&p.d>Math.max(t.metres*25,t.record?7400:800))continue;
    if(p.d>145){
      trace(v,t.lines,selected?'#9f4d36':'#455a66',selected?3:2.2,true,[6,5]);
    }
    for(const mouth of t.portals){
      const [x,y,depth]=v.screen(...mouth.p,8.8+liftAtNode(v.opt,mouth));
      if(!visible(v,x,y,depth)||depth>p.d*1.72||p.d<93)continue;
      const show=!!t.record||!!t.name||selected;
      if(!show&&p.d>880)continue;
      const box=[x-13,y-23,x+13,y+3];
      if(occupied.some(q=>overlaps(q,box))&&!selected)continue;
      c.save();c.translate(x,y);
      c.fillStyle=selected?vermilion:'#30414a';
      c.beginPath();c.roundRect(-10,-19,20,19,[10,10,3,3]);c.fill();
      c.strokeStyle='white';c.lineWidth=1.6;c.stroke();
      c.beginPath();c.moveTo(-5,-4);c.arc(0,-9,5,Math.PI,0);c.lineTo(5,-4);
      c.moveTo(-3,-2);c.lineTo(-1,-7);c.moveTo(3,-2);c.lineTo(1,-7);c.stroke();
      c.restore();
      v.hits.push({item:mouth,x,y:y-10,box,r:14});occupied.push(box);
      if(show&&mouth.index===0&&p.d>280&&p.d<3600){
        const name=t.name||'Tunnel · '+t.line;
        const half=name.length*3.35+14;
        const tag=[x-half,y-54,x+half,y-24];
        if(x>half&&x<v.w-half&&y>v.inset.top+21&&!occupied.some(q=>overlaps(q,tag))){
          const label=badge(c,x,y-25,name,false);
          occupied.push(label);v.hits.push({item:t,x,y:y-36,box:label,r:10});
        }
      }
    }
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
    const [x,y,d]=v.screen(...m.p.slice(0,2),routeLift(v.opt,...m.p));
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
    const pt=sel.type==='post'?v.screen(sel.p[0],sel.p[1],routeLift(v.opt,...sel.p)):v.screen(...(sel.draw||sel.p));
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
    if(s.street&&s!==focus&&!called.has(s))continue;
    if(!v.layers.stations&&s!==focus&&!called.has(s))continue;
    if(v.path&&!called.has(s)&&p.d>6800&&s!==focus)continue;
    if(!s.board.length&&p.d>26000&&s!==focus)continue;
    if(Math.abs(s.p[0]-p.x)>p.d*2.5||Math.abs(s.p[1]-p.z)>p.d*2.5)continue;
    const pt=v.screen(...s.p,.7+routeLift(v.opt,...s.p));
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
    if(y<v.inset.top+26||y>v.h-v.inset.bottom-22||x<v.inset.left+r||x>v.w-v.inset.right-r||occupied.some(q=>overlaps(q,box)))continue;
    if(dense){
      const text=name.includes('Keleti')?'Budapest':name.split(',')[0];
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
  if(v.clear)return;
  c.lineCap=c.lineJoin='round';
  const occupied=[];
  routes(v);
  tunnels(v,occupied);
  placeMarkers(v,occupied);
  trackMarkers(v,occupied);
  if(v.cursor){
    const [x,y]=v.screen(...v.cursor.slice(0,2),routeLift(v.opt,...v.cursor));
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
  if(!v.opt)return null;
  const where=v.groundAt(x,y);
  if(!where)return null;
  const radius=v.metres*14/Math.sin(v.pose.pitch);
  if(v.pose.d<2100){
    // Intersect at the drawn deck heights, highest first. A ground ray
    // alone can select the lower line when the pointer is on the bridge.
    const reach=45/Math.sin(v.pose.pitch)+radius;
    const candidates=[];
    if(v.layers.tracks)for(const l of v.geo.raised.near(...where,reach))
      if(l.deck)candidates.push([l,levelY(v.opt,l.deck)+.395,l.danube?3.4:2.26]);
    if(v.layers.crossings&&v.pose.d<1600)for(const l of v.geo.streets.near(...where,reach))
      if(l.type==='overpass')candidates.push([l,levelY(v.opt,l.level)+.045,l.width*.5]);
    let highest=-Infinity;
    for(const [l,level,w] of candidates){
      const elevated=v.groundAt(x,y,level,true);
      if(!elevated||level<highest-.06)continue;
      const hit=closest(l,...elevated);
      if(hit.dist>Math.max(w,radius*.48))continue;
      if(level>highest+.06||hit.dist<best){
        nearest=l;best=hit.dist;highest=level;
      }
    }
    if(nearest)return nearest;
  }
  if(v.layers.crossings&&v.pose.d<1600){
    if(v.layers.tracks&&v.pose.d<920)for(const g of v.geo.grade.near(...where,5+radius)){
      const d=Math.hypot(g.p[0]-where[0],g.p[1]-where[1]);
      if(d<Math.max(1.7,radius*.6)&&d<best){nearest=g;best=d;}
    }
    if(nearest)return nearest;
  }
  if(!v.layers.tracks)return null;
  // Select a real track or platform when individual yard roads resolve.
  if(v.pose.d<2100){
    const near=Math.max(radius,2);
    for(const l of v.geo.raised.near(...where,near+35/Math.sin(v.pose.pitch))){
      if(!l.ramp)continue;
      let point=where;
      for(let j=0;j<3;j++){
        const {m}=closest(l,...point);
        const lift=railY(v.opt,l,m,...point)-v.opt.alt(...point);
        point=v.groundAt(x,y,lift+.395)||point;
      }
      const hit=closest(l,...point);
      if(hit.dist<Math.max(1.35,radius*.55)&&hit.dist<best){nearest=l;best=hit.dist;}
    }
    for(const t of v.geo.tables.near(...where,1)){
      if(inside(t.pts,...where))return t;
    }
    for(const l of v.geo.tracks.near(...where,near)){
      if(l.deck||l.ramp)continue;
      if(l.tunnel&&!v.layers.tunnels)continue;
      const hit=closest(l,...where);
      if(hit.dist>Math.max(1.35,radius*.55)||hit.dist>=best)continue;
      best=hit.dist;nearest=l.structure||l;
    }
    if(nearest)return nearest;
    for(const edge of v.geo.platforms.near(...where,near+3)){
      const hit=closest(edge,...where);
      if(hit.dist<Math.max(2,radius*.55)&&hit.dist<best){nearest=edge;best=hit.dist;}
    }
    if(nearest)return nearest;
  }
  if(v.layers.tunnels&&v.pose.d<16000){
    for(const t of v.geo.tunnels.near(...where,radius)){
      for(const line of t.lines){
        const hit=closest(line,...where);
        if(hit.dist<radius*.62&&hit.dist<best){best=hit.dist;nearest=t;}
      }
    }
    if(nearest)return nearest;
  }
  for(const l of v.net.links.near(...where,radius)){
    const hit=closest(l,...where);
    if(hit.dist<radius*.57&&hit.dist<best){nearest=l;best=hit.dist;}
  }
  return nearest;
}
