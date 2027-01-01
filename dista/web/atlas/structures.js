// The existence, position and alignment of a structure come from the map.
// Widths, portal masonry and small approach embankments are miniature scenery.
import {along,clamp,delta} from './geography.js';
import {noise,choose} from './shapes.js';

function quad(parts,a,b,c,d,shade){
  parts.triangle(a,b,c,shade);
  parts.triangle(c,d,a,shade);
}

export function portalModel(parts,opt,portal){
  const {p:[x,z],angle:a,gap,tunnel:t}=portal;
  const u=Math.cos(a),v=Math.sin(a),base=opt.alt(x,z);
  const local=(s,w,h)=>[x+u*s-v*w,base+h,z+v*s+u*w];
  const ground=(s,w)=>{
    const [px,,pz]=local(s,w,0);
    return [px,opt.alt(px,pz)-.28,pz];
  };
  const block=(s,w,h,length,width,height,color)=>{
    const [px,py,pz]=local(s,w,h);
    parts.block(px,py,pz,length,height,width,color,a);
  };
  const cut=t.category==='rail'&&!t.service||t.category==='narrow_gauge';
  const narrow=t.category==='narrow_gauge';
  const half=gap*.5+(narrow?1.99:2.55);
  const top=(t.record?.height_min_m|| (narrow?4.8:6.25))+.39;
  const shoulder=cut?Math.min(top*.52,half*.89):.55;
  const spring=top-shoulder,cap=top+1.3,span=half+1.7;
  const recess=Math.min(8,Math.max(1.7,t.metres*.4));
  const stone=cut?'#afafa5':'#adb4b5';
  // A recessed, unlit interior. The first metres of both mapped tracks
  // extend through the opening. The hillside never becomes a surface track.
  block(recess,0,top*.49,.3,half*2+.6,top+1,'#172024');
  block(recess*.5,0,.132,recess,2*half,.125,'#282d2e');
  for(const s of [-1,1]){
    block(recess*.5,s*(half+.3),spring*.5,recess,.65,spring+.6,'#61615c');
    block(.21,s*(half+.85),spring*.5,.9,1.7,spring+.96,stone);
    block(-.34,s*(half+.305),spring*.5,.38,.65,spring+.8,'#d1d1c5');
    block(-.17,s*(half+.8),.64,1.12,1.91,1.22,'#7c8079');
    block(-.32,s*(half+.38),spring,.44,.96,.25,'#ede5d0');
  }
  // The roof is sampled at the documented height above the rail where
  // a register value exists. The ring shape itself is stylised.
  const steps=opt.range>1000?10:22;
  const arc=(i,offset,s)=>{
    const theta=i*Math.PI/steps;
    return local(s,(half+offset)*Math.cos(theta),spring+(shoulder+offset)*Math.sin(theta));
  };
  for(let i=0;i<steps;i++){
    const a=arc(i,0,0),b=arc(i+1,0,0);
    quad(parts,a,b,arc(i+1,0,recess),arc(i,0,recess),'#636561');
    const crest=k=>local(0,half*Math.cos(Math.PI*k/steps),cap);
    quad(parts,a,b,crest(i+1),crest(i),stone);
    const color=i%3===0?'#cbcbbf':i%3===1?'#dad9cc':'#d6d3c7';
    quad(parts,arc(i,0,-.49),arc(i+1,0,-.49),arc(i+1,.65,-.49),arc(i,.65,-.49),color);
    quad(parts,a,b,arc(i+1,0,-.49),arc(i,0,-.49),'#979b93');
    quad(parts,arc(i,.65,0),arc(i+1,.65,0),arc(i+1,.65,-.49),arc(i,.65,-.49),'#b2b5ac');
    if(opt.range<720)parts.rod(...arc(i,.03,-.5),...arc(i,.64,-.5),.016,'#93968f');
  }
  block(.65,0,cap-.12,1.78,span*2+.66,.4,'#dbdacf');
  block(.6,0,cap-.46,1.5,span*2+.38,.21,'#8e928e');
  for(const side of [-1,1]){
    block(.48,(half+.85)*side,(cap+spring)/2,1.43,1.69,cap-spring,stone);
    const wing=cut?14:3;
    const corner=span+(cut?2.45:.66);
    const out=local(-wing,side*corner,.82);
    const inner=local(0,side*(span-.35),cap);
    const far=ground(-wing,side*corner);
    const behind=ground(0,side*(span-.35));
    quad(parts,inner,out,far,behind,'#979992');
    parts.rod(...inner,...out,.21,'#d3d4ca');
    if(!cut)continue;
    const bank=ground(0,side*(span+9));
    const back=local(7,side*span,cap+1);
    const depth=Math.min(t.metres*.47,33);
    const tail=ground(depth,side*span);
    parts.triangle(inner,out,bank,'#99ac86');
    parts.triangle(inner,bank,back,'#8ca687');
    parts.triangle(bank,back,tail,'#9cb390');
    // Keep vegetation clear of the track and masonry.
    if(opt.buildings)for(let k=0;k<12;k++){
      const n=noise(x+k,z*side),j=noise(k+x,z+side);
      const s=1+11*j,w=side*(span+3+n*5);
      const [px,,pz]=local(s,w,0),y=opt.alt(px,pz);
      parts.crown(px,y+2.7+j*2,pz,2+n,3+n*2.7,
        choose(['#698875','#7d9d79','#78967f','#79977c'],n));
    }
  }
  if(cut){
    const ridge=Math.min(7,t.metres*.23),depth=Math.min(33,t.metres*.47);
    const face=s=>local(0,s*(span-.35),cap-.1);
    const rear=s=>local(ridge,s*span,cap+1);
    quad(parts,face(-1),face(1),rear(1),rear(-1),'#9aac86');
    quad(parts,rear(-1),rear(1),ground(depth,span),ground(depth,-span),'#98ad87');
  }else block(2.6,0,cap-.27,5.1,span*2,.41,stone);
}

// Keep mapped ways continuous where a deck meets plain ground. There is
// no survey of pier heights in this layer, so only model the deck and sides.
export function bridgeModel(parts,track,alt,width){
  parts.ribbon(track,width,(x,z)=>alt(x,z)+.1,'#575f63');
  for(const side of [-1,1]){
    const edge=(width/2-.16)*side;
    parts.ribbon(track,.42,(x,z)=>alt(x,z)+.32,'#bbbcb4',edge);
    parts.ribbon(track,.14,(x,z)=>alt(x,z)+1.21,'#505d60',edge);
    for(let i=1;i<track.length;i++){
      const a=track[i-1],b=track[i],length=delta(a,b);
      if(!length)continue;
      const dx=(b[0]-a[0])/length,dz=(b[1]-a[1])/length;
      for(let d=0;d<length;d+=3.8){
        const x=a[0]+d*dx,z=a[1]+d*dz;
        parts.block(x-dz*edge,alt(x,z)+.75,z+dx*edge,.11,.93,.11,'#677373');
      }
    }
  }
}

export function bufferStop(parts,opt,line,end){
  const m=end?line.length-.65:.65;
  const [x,z,a]=along(line,clamp(m,0,line.length));
  const y=opt.alt(x,z);
  for(const s of [-.7,.7]){
    parts.block(x-Math.sin(a)*s,y+.9,z+Math.cos(a)*s,.42,1.13,.21,'#485254',a);
  }
  parts.block(x,y+1.4,z,.32,.4,2.52,'#b7412f',a);
  parts.block(x,y+1.4,z,.34,.405,1.16,'#f8f3e7',a);
}

// Draw a stationary display bridge from a mapped road at the rim. It never
// connects two open ends in the routing graph. An isolated pit stays empty.
export function tableModel(parts,opt,table,ways){
  const {p,pts,connections}=table;
  const round=table.kind==='turntable';
  const level=h=>(x,z)=>opt.alt(x,z)+h;
  parts.solid(pts,level(-.35),level(.12),'#828985','#686f6f');
  parts.ribbon(pts,.74,level(.27),'#b2b4ac');
  parts.ribbon(pts,.13,level(.29),'#485254');
  if(!connections.length||table.size<5)return;
  const end=connections.reduce((a,b)=>delta(a.p,p)<delta(b.p,p)?a:b);
  const line=ways.get(end.way);
  const [x,z]=end.p;
  const neighbour=along(line,end.end?Math.max(0,line.length-4):4);
  const angle=round?Math.atan2(p[1]-z,p[0]-x):Math.atan2(z-neighbour[1],x-neighbour[0]);
  const dx=Math.cos(angle),dz=Math.sin(angle);
  const local=(s,w,h)=>{
    const u=x+dx*s-dz*w,v=z+dz*s+dx*w;
    return [u,opt.alt(u,v)+h,v];
  };
  // Intersect the actual outline, including oblique rectangular traversers.
  let span=0;
  for(let i=1;i<pts.length;i++){
    const [a,b]=pts[i-1],[c,d]=pts[i],det=dx*(d-b)-dz*(c-a);
    if(Math.abs(det)<.001)continue;
    const f=((a-x)*dz-(b-z)*dx)/det;
    const s=((a-x)*(d-b)-(b-z)*(c-a))/det;
    if(f>=0&&f<=1&&s>span)span=s;
  }
  if(span<4||span>60)return;
  const deck=[end.p,[x+dx*span,z+dz*span]];
  const gauge=clamp((+line.gauge||1435)/1000,.55,2);
  const w=gauge/2+1;
  parts.ribbon(deck,w*2,level(.31),'#889598');
  if(round)parts.block(...local(span*.5,0,.24),2.7,.19,2.7,'#424e52',angle);
  for(const side of [-1,1]){
    parts.ribbon(deck,.21,level(.37),'#374347',side*gauge/2);
    parts.ribbon(deck,.11,level(.399),'#d9dfdb',side*gauge/2);
    const offset=side*(w-.12);
    parts.rod(...local(.4,offset,1.26),...local(span-.4,offset,1.26),.057,'#e5bf66');
    const n=Math.ceil(span/2.5);
    for(let i=0;i<=n;i++){
      const m=.4+(span-.8)*i/n;
      parts.rod(...local(m,offset,.3),...local(m,offset,1.29),.048,'#526467');
    }
  }
  if(span>10){
    parts.block(...local(3,w+.28,1.33),2.34,2,1.55,'#c7d1ca',angle);
    parts.block(...local(3,w+.28,1.77),2.4,.74,1.58,'#526469',angle);
    parts.block(...local(3,w+.28,2.42),2.58,.2,1.8,'#46585d',angle);
  }
}
