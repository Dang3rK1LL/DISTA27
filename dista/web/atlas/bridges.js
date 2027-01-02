// The evidence fixes the deck centre lines and which tracks go above.
// Structural dimensions are miniature scenery. See docs/rail-bridges.md.
import {along,clamp,delta} from './geography.js';
import {levelY} from './levels.js';

const steel='#566c70',chord='#56767a',concrete='#afb1a7',edge='#c3c6bd';

function panel(parts,a,b,c,d,shade){
  parts.triangle(a,b,c,shade);
  parts.triangle(c,b,d,shade);
}

// Local normals follow curved decks. Both sides meet the rail samples at
// the same heights so sleepers, retaining walls and the deck stay together.
function section(pts,i){
  const [x,z,y]=pts[i],a=pts[Math.max(0,i-1)],b=pts[Math.min(i+1,pts.length-1)];
  const d=delta(a,b)||1;
  return (s,h=0)=>[x+(a[1]-b[1])*s/d,y+h,z+(b[0]-a[0])*s/d];
}

export function approachModel(parts,opt,pts,width,shade='#94958e'){
  const w=width*.5;
  parts.ribbon(pts,width,(x,z,i)=>pts[i][2]+.105,shade);
  for(const s of [-1,1]){
    let prev;
    for(let i=0;i<pts.length;i++){
      const point=section(pts,i);
      const top=point(s*w,.11),lift=top[1]-opt.alt(top[0],top[2]);
      const base=point(s*(w+clamp(lift*.23,0,1.08)));
      base[1]=Math.min(top[1]-.12,opt.alt(base[0],base[2])-.27);
      if(prev&&(lift>.14||prev.lift>.14)){
        panel(parts,prev.top,top,prev.base,base,'#a4a59a');
        if(opt.range<1250&&lift>.7&&prev.lift>.7)parts.rod(...prev.top,...top,.095,edge);
      }
      prev={top,base,lift};
    }
  }
}

function girder(parts,a,b,w,h,color){
  const dx=b[0]-a[0],dy=b[1]-a[1],dz=b[2]-a[2];
  parts.block((a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2,
    Math.hypot(dx,dy,dz)+.06,h,w,color,Math.atan2(dz,dx),Math.atan2(dy,Math.hypot(dx,dz)));
}

function truss(parts,opt,line,lo,hi,w,y){
  const n=line.danube?50:Math.max(4,2*Math.round(line.length/17));
  const step=line.length/n,h=line.danube?10.3:8.7;
  const detailed=opt.range<=1250;
  let previous;
  for(let i=Math.floor(lo/step);i<=Math.min(n,Math.ceil(hi/step));i++){
    const [x,z,a]=along(line,i*step);
    const at=(s,t)=>[x-Math.sin(a)*s,y+t,z+Math.cos(a)*s];
    girder(parts,at(-w,h),at(w,h),.31,.37,chord);
    if(previous&&detailed){
      girder(parts,previous(-w,h),at(w,h),.14,.16,steel);
      girder(parts,previous(w,h),at(-w,h),.14,.16,steel);
      if(line.power==='contact_line'){
        parts.rod(...at(0,h),...at(0,6.1),.05,steel);
        parts.rod(...at(-.85,h),...at(0,h-1.6),.055,steel);
      }
    }
    for(const s of [-w,w]){
      const upright=!i||i===n||line.danube&&i%10===5;
      if(upright||detailed)
        parts.block(...at(s,h/2),upright?.54:.17,h,.3,steel,a);
      if(!previous)continue;
      girder(parts,previous(s,h),at(s,h),.48,.57,chord);
      girder(parts,previous(s,.18),at(s,.18),.45,.54,steel);
      girder(parts,previous(s,i%2?h:.2),at(s,i%2?.2:h),.3,.38,chord);
      if(detailed){
        girder(parts,previous(s,h+.31),at(s,h+.31),.53,.08,'#89a19c');
        parts.block(...at(s,h),.72,.79,.51,steel,a);
        parts.block(...at(s,.3),.87,.82,.49,steel,a);
      }
    }
    previous=at;
  }
}

function supports(parts,opt,line,lo,hi,w,y,depth){
  for(const cm of line.deck[5]){
    const m=cm/100;
    if(m<lo-.01||m>hi+.01)continue;
    const [x,z,a]=along(line,m);
    const end=m<.02||m>line.length-.02,large=line.danube;
    const length=large?end?1.4:2.25:end?1.1:1.45;
    const breadth=large?7.53:end?2*w-.28:Math.min(3.55,w*1.25);
    const top=y-depth,ground=opt.alt(x,z)-.66;
    if(top<=ground)continue;
    parts.block(x,(top+ground)/2,z,length,top-ground,breadth,concrete,a);
    parts.block(x,top-.24,z,length+.41,.51,breadth+.2,'#939991',a);
    if(large&&!end){
      parts.block(x,ground+.59,z,length+.55,1.43,breadth+.09,'#878e89',a);
      parts.block(x,top-1.04,z,length+.29,.36,breadth+.13,edge,a);
    }
  }
}

export function bridgeModel(parts,opt,line,track,lo,hi,width){
  const y=levelY(opt,line.deck),trussed=line.deck[2]==='truss';
  const w=line.danube?3.43:width*.5;
  const depth=trussed?1.15:line.length<15?.49:.84;
  parts.ribbon(track,w*2,()=>y+.105,'#868c89');
  parts.ribbon(track,w*2,()=>y-depth,'#626d70');
  const sections=track.map((_,i)=>section(track,i));
  for(let i=0;i<sections.length;i++){
    const here=sections[i];
    if(i===0||i===sections.length-1){
      panel(parts,here(-w,.1),here(w,.1),here(-w,-depth),here(w,-depth),steel);
    }
    if(!i)continue;
    const prev=sections[i-1];
    for(const s of [-1,1]){
      const t=w*s;
      panel(parts,prev(t,.1),here(t,.1),prev(t,-depth),here(t,-depth),trussed?chord:'#89918d');
      if(opt.range>2200)continue;
      girder(parts,prev(t,-depth+.06),here(t,-depth+.06),.15,.18,steel);
      girder(parts,prev(t,.14),here(t,.14),.21,.19,edge);
      parts.rod(...prev(t,1.23),...here(t,1.23),.065,steel);
      if(opt.range>1250)continue;
      parts.rod(...prev(t,.66),...here(t,.66),.039,steel);
      const n=Math.ceil(delta(track[i-1],track[i])/2.3);
      const a=prev(t),b=here(t);
      for(let j=0;j<n;j++)
        parts.block(a[0]+(b[0]-a[0])*j/n,y+.7,a[2]+(b[2]-a[2])*j/n,.076,1.06,.076,steel);
    }
  }
  supports(parts,opt,line,lo,hi,w,y,depth);
  if(trussed)truss(parts,opt,line,lo,hi,w-.44,y);
}
