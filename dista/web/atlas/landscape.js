import * as T from './three.js';
import {closest,unpack} from './geography.js';

export function neighbourhood(geo,x,z,radius) {
  const town={b:[],s:[],c:[],t:[],r:[],h:[],w:[],g:[],a:[],f:[],p:[]};
  if(radius>9000)return town;
  for(let i=Math.floor((x-radius)/1000)-1;i<=Math.floor((x+radius)/1000)+1;i++)
    for(let j=Math.floor((z-radius)/1000)-1;j<=Math.floor((z+radius)/1000)+1;j++){
      const group=geo.towns[i+','+j];
      if(!group)continue;
      for(const [kind,value,raw] of group){
        const dist=Math.hypot(raw[0]-x,raw[1]-z);
        if(dist>radius+(['r','h','f','p'].includes(kind)?950:180))continue;
        const pts=unpack(raw);
        let box=null;
        if(kind==='b'||kind==='s'){
          const x=pts.map(p=>p[0]),z=pts.map(p=>p[1]);
          box=[Math.min(...x),Math.min(...z),Math.max(...x),Math.max(...z)];
        }
        town[kind].push({pts,value,dist,box});
      }
    }
  return town;
}

function printMap(geo,opt,town) {
  const {x,z,r,range}=opt;
  const canvas=document.createElement('canvas'),N=range>120000?3072:2048;
  canvas.width=canvas.height=N;
  const ctx=canvas.getContext('2d',{alpha:false}),unit=2*r/N;
  ctx.fillStyle='#e2e5df';ctx.fillRect(0,0,N,N);
  ctx.setTransform(1/unit,0,0,1/unit,(r-x)/unit,(r-z)/unit);
  ctx.lineJoin='round';ctx.lineCap='round';
  function path(pts){
    ctx.moveTo(...pts[0]);
    for(let i=1;i<pts.length;i++)ctx.lineTo(...pts[i]);
  }
  function fill(pts,color){
    ctx.beginPath();path(pts);ctx.fillStyle=color;ctx.fill();
  }
  const {west,north,pitch}=geo.water;
  const land=geo.cover;
  ctx.globalAlpha=range<2400?.44:range<15000?.57:.85;
  ctx.imageSmoothingQuality='high';
  ctx.drawImage(land,west,north,land.width*pitch,land.height*pitch);
  ctx.globalAlpha=1;
  const fields=['#dcded0','#d3dbca','#d9dfd0','#dedccd','#d6dec9','#dadcc9'];
  for(const t of town.p){
    const [u,v]=t.pts[0];
    fill(t.pts,t.value?'#cad5be':fields[Math.abs(u+v)%fields.length]);
    ctx.strokeStyle='#c1cbb9';ctx.lineWidth=1.5;ctx.stroke();
  }
  for(const [k,c] of [['g','#c9d6c3'],['f','#b8cab7'],['a','#d5d6d3']])
    for(const t of town[k])fill(t.pts,c);
  if(range<140000)for(const {pts,holes} of geo.lakes.near(x,z,r)){
    ctx.beginPath();path(pts);for(const h of holes)if(h.length)path(h);
    ctx.fillStyle='#93bbca';ctx.fill('evenodd');
    ctx.strokeStyle='#c2d6d8';ctx.lineWidth=1.5*unit;ctx.stroke();
  }
  if(range>=340&&range<=70000){
    // At district scale we can afford all the streets near a station, at
    // regional scale draw only the larger roads and watercourses.
    const radius=Math.min(75000,r)+10000;
    const minWidth=range>33000?8:range>15000?6:4;
    for(let i=Math.floor((x-radius)/5000);i<=Math.floor((x+radius)/5000);i++)
      for(let j=Math.floor((z-radius)/5000);j<=Math.floor((z+radius)/5000);j++){
        const group=geo.roads[i+','+j];
        if(!group)continue;
        for(const [width,raw,overpass] of group){
          if(overpass&&opt.streets&&range<=2200)continue;
          if(Math.abs(width)<minWidth)continue;
          ctx.beginPath();path(unpack(raw));
          ctx.strokeStyle=width<0?'#99bcc7':width>7?'#fffef9':'#f6f7f5';
          ctx.lineWidth=Math.max(Math.abs(width),unit*(Math.abs(width)>7?1.5:.85));
          ctx.stroke();
        }
      }
  }
  if(range>40000){
    ctx.beginPath();path(geo.border);ctx.closePath();
    ctx.rect(x-r,z-r,2*r,2*r);
    ctx.fillStyle='#e9edeb';ctx.fill('evenodd');
    ctx.beginPath();path(geo.border);ctx.closePath();
    ctx.lineWidth=unit*1.25;ctx.strokeStyle='#a5afa9';ctx.stroke();
  }
  for(const {pts,value} of town.w){
    ctx.strokeStyle='#9fbfca';ctx.lineWidth=value;ctx.beginPath();path(pts);ctx.stroke();
  }
  // Existing street outlines and broad roofs, also visible beyond the
  // radius where individual buildings are drawn.
  for(const kind of ['b','c','s'])for(const {pts,dist} of town[kind]){
    fill(pts,dist<opt.detail?'#b9bfba':'#cdd1ce');
  }
  for(const edge of [true,false]){
    for(const kind of ['r','h'])for(const {pts,value} of town[kind]){
      if(kind==='h'&&opt.streets&&range<=2200)continue;
      if(value<3&&range>1500)continue;
      ctx.strokeStyle=edge?'#c5c9c6':value>=7?'#fafaf7':value>=4?'#f6f7f4':'#efefed';
      ctx.lineWidth=value+(edge?1.45:0);
      ctx.beginPath();path(pts);ctx.stroke();
    }
  }
  for(const line of opt.tracks){
    if(line.tunnel)continue;
    // At local scale the deck casts its own shadow. A line printed on
    // the riverbed would otherwise look like a second track.
    if(line.deck&&range<=4000&&closest(line,x,z).dist<opt.detail+40)continue;
    ctx.beginPath();path(line.pts);
    ctx.lineWidth=range<1700?5.4:Math.max(unit*1.4,4);
    ctx.strokeStyle=range<1800?'#aaaead':line.service?'#9ca39e':'#868b89';
    ctx.stroke();
  }
  if(range<2400){
    // Soft contact shadows help seat the miniatures on the ground.
    ctx.save();ctx.translate(-1.6,1.3);
    for(const k of ['b','s'])for(const {pts,dist} of town[k]){
      if(dist>opt.detail)continue;
      ctx.beginPath();path(pts);ctx.closePath();
      ctx.strokeStyle='rgba(73,83,79,.11)';ctx.lineWidth=4;ctx.stroke();
    }
    ctx.restore();
    for(const {pts:[[u,v]],dist} of town.t){
      if(dist>opt.detail)continue;
      ctx.fillStyle='rgba(60,79,64,.18)';
      ctx.beginPath();ctx.ellipse(u-1,v+1,3.8,2.4,-.4,0,Math.PI*2);ctx.fill();
    }
  }
  const texture=new T.CanvasTexture(canvas);
  texture.colorSpace=T.SRGBColorSpace;
  texture.anisotropy=4;
  return texture;
}

export function terrain(geo,opt,town) {
  const {x,z,r,range}=opt;
  const n=range>70000?460:range>7500?300:140;
  const geom=new T.PlaneGeometry(2*r,2*r,n,n);
  geom.rotateX(-Math.PI/2);
  const pts=geom.attributes.position;
  for(let i=0;i<pts.count;i++){
    const u=x+pts.getX(i),v=z+pts.getZ(i);
    pts.setXYZ(i,u,opt.alt(u,v),v);
  }
  geom.computeVertexNormals();
  const mat=new T.MeshLambertMaterial({map:printMap(geo,opt,town),polygonOffset:true,
    polygonOffsetUnits:1,polygonOffsetFactor:1});
  const mesh=new T.Mesh(geom,mat);
  mesh.receiveShadow=true;
  return mesh;
}
