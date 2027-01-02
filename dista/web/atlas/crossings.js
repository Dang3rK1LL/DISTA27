// The crossing layer records topology. All vertical dimensions and materials
// here are for the scale model and never enter speeds or route selection.
import {along,closest,delta,mix} from './geography.js';
import {Parts} from './shapes.js';
import {levelY,liftAtNode,roadY} from './levels.js';
import {approachModel} from './bridges.js';

const kerb='#d8d8cf',steel='#5b6769',concrete='#afb1aa';
const sideWidth=street=>street.walk?1.52:street.width<3?.16:.53;
const halfWidth=street=>street.width*.5+sideWidth(street);

export function nearStreet(grid,x,z,margin){
  return grid.near(x,z,20+margin).some(s=>closest(s,x,z).dist<halfWidth(s)+margin);
}

function wall(parts,a,b,c,d,shade){
  parts.triangle(a,b,c,shade);
  parts.triangle(c,b,d,shade);
}

function streetModel(parts,opt,street,junctions){
  const {pts,width,lift,kind}=street;
  const deck=street.type==='overpass',side=sideWidth(street),w=halfWidth(street);
  const detailed=opt.range<=665;
  const road=width>=4&&kind!=='pedestrian';
  const levels=pts.map(([x,z],i)=>roadY(opt,street,x,z,lift[i])+.045);
  const top=(x,z,i)=>levels[i];
  const band=(offset,breadth,h,color)=>parts.ribbon(pts,breadth,(x,z,i)=>levels[i]+h,color,offset);
  const junction=(x,z)=>junctions.near(x,z,11).some(q=>delta(q.p,[x,z])<q.width*.5+1.55);
  const thickness=road?.9:.52;
  const points=pts.map(([x,z],i)=>{
    const a=pts[Math.max(0,i-1)],b=pts[Math.min(pts.length-1,i+1)];
    const d=delta(a,b)||1;
    return (s,h=0)=>[x+(a[1]-b[1])*s/d,levels[i]+h,z+(b[0]-a[0])*s/d];
  });
  const floor=(i,offset)=>{
    const [x,y,z]=points[i](offset);
    return [x,deck?y-thickness:opt.alt(x,z)-.48,z];
  };
  if(deck)band(0,w*2,-thickness,'#767f7c');
  parts.ribbon(pts,2*w,top,road?'#aaafaf':'#cecfc8');
  for(const s of [-1,1]){
    for(let i=1;i<pts.length;i++){
      const a=points[i-1](s*w),b=points[i](s*w);
      const c=floor(i-1,s*w),d=floor(i,s*w);
      const joint=!deck&&junction((pts[i-1][0]+pts[i][0])/2,(pts[i-1][1]+pts[i][1])/2);
      if(!joint){
        const paint=(offset,size,h,col)=>{
          const a0=s*(offset-size),a1=s*offset;
          wall(parts,points[i-1](a0,h),points[i-1](a1,h),points[i](a0,h),points[i](a1,h),col);
        };
        paint(w,side,.075,kerb);
        if(road)paint(width*.5-.1,.095,.03,'#f3eee1');
      }
      wall(parts,a,b,c,d,deck?'#909897':concrete);
      if(!deck){
        if(!detailed||joint||Math.min(lift[i-1],lift[i])<.2)continue;
        parts.rod(...a,...b,.14,'#939c95');
        // A low parapet along the top of the retaining wall.
        const upper=points[i-1](s*w,.66),finish=points[i](s*w,.66);
        wall(parts,a,b,upper,finish,'#b5b8b2');
        parts.rod(...upper,...finish,.08,'#747f7c');
        parts.rod(...a,...c,.097,'#969d96');
        continue;
      }
      const edgeA=points[i-1](s*w,.14),edgeB=points[i](s*w,.14);
      wall(parts,a,b,edgeA,edgeB,'#bfc1b6');
      parts.rod(...c,...d,.136,steel);
      const start=points[i-1](s*(w-.12),1.1),end=points[i](s*(w-.12),1.1);
      parts.rod(...start,...end,.081,steel);
      if(!detailed)continue;
      parts.rod(...points[i-1](s*(w-.12),.59),...points[i](s*(w-.12),.59),.045,steel);
      const n=Math.ceil(delta(pts[i-1],pts[i])/1.84);
      for(let j=0;j<=n;j++){
        const [x,y,z]=start.map((u,k)=>mix(u,end[k],j/n));
        parts.block(x,y-.51,z,.095,1.08,.095,steel);
      }
    }
  }
  for(const j of [0,pts.length-1]){
    if(lift[j]<.01)continue;
    wall(parts,points[j](-w),points[j](w),floor(j,-w),floor(j,w),deck?steel:concrete);
  }
  if(detailed&&road&&width>=6){
    for(let m=2;m<street.length;m+=6){
      const [x,z,a]=along(street,m);
      if(junction(x,z))continue;
      const i=street.at.findIndex(d=>d>=m);
      const f=(m-street.at[i-1])/(street.at[i]-street.at[i-1]||1);
      const grade=(levels[i]-levels[i-1])/(street.at[i]-street.at[i-1]||1);
      const y=mix(levels[i-1],levels[i],f);
      parts.block(x,y+.044,z,Math.min(2.6,2*(street.length-m)),.028,.137,'#faf6e9',a,Math.atan(grade));
    }
  }
  if(!deck)return;
  // Seat each deck on abutments, with intermediate piers on long spans.
  // Never run an illustrative support through a mapped rail.
  const n=Math.max(1,Math.ceil(street.length/32));
  for(let j=0;j<=n;j++){
    const end=j===0||j===n;
    const m=j===0?.12:j===n?street.length-.12:street.length*j/n;
    const [x,z,a]=along(street,m),dx=-Math.sin(a),dz=Math.cos(a);
    const nearby=opt.trackGrid.near(x,z,w+5).filter(t=>!t.tunnel);
    const clear=o=>nearby.every(t=>closest(t,x+dx*o,z+dz*o).dist>2.65);
    const landing=end&&street.ends?.find(e=>e.side===Number(j===n));
    if(landing?.kind==='lift'){
      const base=opt.alt(x,z);
      parts.block(x,base+5,z,3.55,10,3.34,'#788e94',a);
      for(const h of [1.8,5.4,8.2,10.05])parts.block(x,base+h,z,3.61,.29,3.4,'#c7ccc7',a);
      continue;
    }
    const broad=end&&Array.from({length:Math.ceil(w)*2+1},(_,k)=>k-Math.ceil(w)).every(clear);
    const supports=broad?[0]:w>3?[-w*.68,w*.68]:[0];
    const y=levelY(opt,street.level)-thickness;
    for(const o of supports){
      if(!clear(o))continue;
      const u=x+dx*o,v=z+dz*o,bottom=opt.alt(u,v)-1;
      const ww=broad?2*w-.28:Math.min(1.05,w*.62);
      parts.block(u,(y+bottom)/2,v,end?1.11:.96,y-bottom+.13,ww,concrete,a);
      parts.block(u,y-.19,v,1.37,.53,ww+.35,'#919997',a);
    }
  }
}

// A panel sits between the sleeper tops and rail heads. Only shared road /
// rail crossing nodes receive one. No barrier state or priority is inferred.
function gradeModel(parts,opt,point){
  const {p:[x,z],angle,width}=point;
  const u=Math.cos(angle),v=Math.sin(angle);
  const pts=[-5,-2.5,0,2.5,5].map(s=>[x+s*u,z+s*v]);
  const height=liftAtNode(opt,point);
  const top=(a,b,i)=>opt.alt(a,b)+(i===0||i===4?.025:.348+height);
  if(height>0){
    // The street below follows the mapped junctions. Keep just the
    // flush panel on top of it where a road meets a raised approach.
    pts.pop();pts.shift();
  }
  const surface=height>0?(a,b)=>opt.alt(a,b)+height+.348:top;
  parts.ribbon(pts,width,surface,'#a9aca7');
  if(width>4)for(const s of [-1,1]){
    parts.ribbon(pts,.135,(a,b,i)=>surface(a,b,i)+.012,'#f3edda',s*(width*.5-.25));
  }
}

export function crossingModel(geo,opt){
  const parts=new Parts();
  if(opt.tracks.length)for(const {pts,width,levels} of geo.aprons.near(opt.x,opt.z,opt.detail+45)){
    const surface=pts.map(([x,z],i)=>[x,z,opt.alt(x,z)+levelY(opt,levels[i])]);
    approachModel(parts,opt,surface,width,'#bdbfba');
  }
  for(const street of geo.streets.near(opt.x,opt.z,opt.detail+155)){
    streetModel(parts,opt,street,geo.junctions);
  }
  for(const joint of geo.junctions.near(opt.x,opt.z,opt.detail+155)){
    const {p:[x,z],width,lift}=joint;
    if(lift<.03||width<3)continue;
    const radius=width*.60;
    const pts=Array.from({length:16},(_,i)=>[x+radius*Math.cos(i*Math.PI/8),z+radius*Math.sin(i*Math.PI/8)]);
    const y=roadY(opt,joint,x,z,lift)+.113;
    parts.solid(pts,y-.64,y,concrete,'#aaafaf');
  }
  if(opt.range<=1250&&opt.tracks.length){
    for(const point of geo.grade.near(opt.x,opt.z,opt.detail))gradeModel(parts,opt,point);
  }
  return parts.finish();
}
