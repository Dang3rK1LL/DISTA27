// All levels are drawing coordinates. The published longitudinal profile
// and train running times do not depend on these estimates.
import {along,clamp,closest,mix} from './geography.js';

// A deck stores an absolute Y for relief and a height above zero for the
// flat map. Thus a long span stays level across the valley, even over water.
export const levelY=(opt,levels)=>levels[opt.factor?1:0]/100;
export const liftAtNode=(opt,point)=>point.lift?levelY(opt,point.lift):0;

export function rampLift(opt,line,m){
  const r=line.ramp;
  if(!r)return 0;
  let a=0,b=r.length/3-1;
  const cm=m*100;
  while(b-a>1){
    const j=(a+b)>>1;
    if(r[3*j]<cm)a=j;else b=j;
  }
  const i=a*3,k=i+(opt.factor?2:1);
  const f=clamp((cm-r[i])/(r[i+3]-r[i]||1),0,1);
  return mix(r[k],r[k+3],f)/100;
}

export function railY(opt,line,m,x,z){
  return line.deck?levelY(opt,line.deck):opt.alt(x,z)+rampLift(opt,line,m);
}

export function roadY(opt,street,x,z,lift){
  const base=opt.alt(x,z);
  if(!lift)return base;
  if(lift===1)return levelY(opt,street.level);
  return base+Math.max(.15,levelY(opt,street.level)-base)*lift;
}

// Split at all original vertices AND at the start and end of any ramp.
// This avoids drawing a ramp across the lower track on a long straight.
export function railSamples(opt,line,lo,hi,spacing){
  let distances=[lo,...line.at.filter(m=>m>lo&&m<hi),hi];
  if(line.ramp){
    for(let i=0;i<line.ramp.length;i+=3){
      const m=line.ramp[i]/100;
      if(m>lo&&m<hi)distances.push(m);
    }
    distances.sort((a,b)=>a-b);
    distances=distances.filter((m,i)=>!i||m-distances[i-1]>.01);
  }
  const track=[];
  function append(m){
    const [x,z]=along(line,m);
    track.push([x,z,railY(opt,line,m,x,z),m]);
  }
  append(lo);
  for(let i=1;i<distances.length;i++){
    const a=distances[i-1],b=distances[i],n=Math.ceil((b-a)/spacing);
    for(let j=1;j<=n;j++)append(mix(a,b,j/n));
  }
  return track;
}

// A GTFS path may run alongside several physical tracks. Use the heading
// at a crossing, so a route below cannot jump up to the railway.
export function routeLift(opt,x,z,angle,tolerance=2.2){
  if(!opt.raised||opt.range>4000||Math.hypot(opt.x-x,opt.z-z)>opt.detail+40)return 0;
  let best=tolerance,lift=0;
  for(const line of opt.raised.near(x,z,tolerance)){
    const {dist,m}=closest(line,x,z);
    if(dist>=best)continue;
    const [u,v,a]=along(line,m);
    if(angle!=null&&Math.abs(Math.cos(angle-a))<.89)continue;
    best=dist;
    lift=railY(opt,line,m,u,v)-opt.alt(x,z);
  }
  return lift;
}
