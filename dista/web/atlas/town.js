import {Parts,noise,choose} from './shapes.js';
import {delta,closest} from './geography.js';

const leaves=['#7b9980','#91a889','#91aa91','#abc098','#88a397','#9fb796'];
const facades=['#edece5','#f2f2ef','#ecedea','#ecece6','#e8e8e6'];
const roofs=['#d0d1cb','#cccdc9','#dddfdc','#d6d5cf','#e9e9e1','#d4c8bd'];

function tree(batch,opt,x,z) {
  if(opt.trackGrid.near(x,z,4).some(l=>!l.tunnel&&closest(l,x,z).dist<3.6))return;
  const size=noise(x,z),h=4+6*size,y=opt.alt(x,z);
  if(opt.range<1150)batch.block(x,y+h*.24,z,.34,h*.51,.34,'#827970');
  const slim=noise(x+11,z)<.17;
  batch.crown(x,y+h*.63,z,h*(slim?.28:.36),h*.49,
    choose(leaves,noise(z,x)),slim);
}

function building(batch,opt,house,kind) {
  const {pts,value,dist}=house;
  if(pts.length<3||dist>opt.detail)return;
  const [x,z]=pts[0],n=noise(x,z);
  const canopy=kind==='c',station=kind==='s';
  const base=opt.alt(x,z);
  const estimated=station?10:canopy?4.6:5+Math.round(n*opt.density)*3;
  const h=value||estimated;
  const {box}=house;
  const through=!canopy&&opt.covers.some(l=>
    l.box[0]<box[2]&&l.box[2]>box[0]&&l.box[1]<box[3]&&l.box[3]>box[1]&&
    (l.pts.some(([a,b])=>inside(pts,a,b))||inside(pts,...l.center)));
  const top=base+(through?Math.max(h,7.4):h);
  const wall=canopy?'#a1a7a4':station?'#ede0c6':choose(facades,n);
  const roof=station?'#91999b':canopy?'#dce0dd':choose(roofs,noise(z,x));
  batch.solid(pts,canopy?top-.38:through?base+6.6:base-4,top,wall,roof);
  if(opt.range>1200||dist>opt.detail*.82||canopy||through)return;
  const floors=Math.max(1,Math.round(h/3.25));
  for(let i=1;i<pts.length;i++){
    const a=pts[i-1],b=pts[i],len=delta(a,b);
    if(len<5)continue;
    const dx=b[0]-a[0],dz=b[1]-a[1],rot=Math.atan2(dz,dx);
    batch.block(a[0]+dx/2,top-.12,a[1]+dz/2,len+.16,.32,.28,'#bfc1be',rot);
    if(len>130||dist>560||opt.range>835||!h||h<5)continue;
    const windows=Math.floor(len/(station?3.5:5.4));
    for(let j=0;j<windows;j++){
      const t=(j+.5)/windows;
      for(let k=0;k<Math.min(10,floors);k++){
        batch.block(a[0]+t*dx,top-(k+.52)*(h/floors),a[1]+t*dz,
          station?1.42:2.45,station?1.95:1.55,.18,station?'#68747b':'#b0b9ba',rot);
      }
    }
  }
}

function inside(poly,x,z){
  let odd=false;
  for(let j=poly.length-1,i=0;i<poly.length;j=i++){
    const [a,b]=poly[i],[c,d]=poly[j];
    if((b>z)!==(d>z)&&x<(c-a)*(z-b)/(d-b)+a)odd=!odd;
  }
  return odd;
}

export function townModel(opt,town) {
  const batch=new Parts();
  opt.density=town.b.filter(b=>b.dist<460).length>145?3:1;
  for(const kind of ['b','c','s'])for(const house of town[kind])building(batch,opt,house,kind);
  for(const {pts,dist} of town.t)if(dist<opt.detail)tree(batch,opt,...pts[0]);
  // Where no individual trees are mapped, use a repeatable stylised
  // canopy inside the actual outline of a wood or park.
  let count=0;
  for(const {pts,dist} of [...town.f,...town.g]){
    if(dist>opt.detail||pts.length<4||count>1700)continue;
    const xs=pts.map(p=>p[0]),zs=pts.map(p=>p[1]);
    const loX=Math.min(...xs),hiX=Math.max(...xs),loZ=Math.min(...zs),hiZ=Math.max(...zs);
    const step=opt.range<1300?12:19;
    const startX=Math.ceil(Math.max(loX,opt.x-opt.detail)/step)*step;
    const startZ=Math.ceil(Math.max(loZ,opt.z-opt.detail)/step)*step;
    for(let x=startX;x<Math.min(hiX,opt.x+opt.detail);x+=step){
      for(let z=startZ;z<Math.min(hiZ,opt.z+opt.detail);z+=step){
        if(noise(x,z)<.42)continue;
        const u=x+noise(x,z)*step*.56,v=z+noise(z,x)*step*.7;
        if(!inside(pts,u,v))continue;
        tree(batch,opt,u,v);count++;
      }
    }
  }
  for(const {pts,value,dist} of town.h)if(dist<opt.detail){
    batch.ribbon(pts,value+1,(x,z)=>opt.alt(x,z)+5.5,'#868e91');
    batch.ribbon(pts,value,(x,z)=>opt.alt(x,z)+5.58,'#dddeda');
  }
  return batch.finish();
}
