// Geography belongs to the viewer. Coordinates are metres on a local drawing
// plane. A railway chainage stays in its own distance system throughout.
export const clamp=(x,lo,hi)=>Math.max(lo,Math.min(x,hi));
export const project=(lon,lat)=>[(lon-19.5)*75800,(47.2-lat)*111100];
export const degrees=(x,z)=>[x/75800+19.5,47.2-z/111100];
export const pair=(a,b)=>a<b?a+'|'+b:b+'|'+a;
export const delta=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
export const mix=(a,b,t)=>a+(b-a)*t;
export const wrap=a=>Math.atan2(Math.sin(a),Math.cos(a));
export function inside(poly,x,z){
  let odd=false;
  for(let j=poly.length-1,i=0;i<poly.length;j=i++){
    const [a,b]=poly[i],[c,d]=poly[j];
    if((b>z)!==(d>z)&&x<(c-a)*(z-b)/(d-b)+a)odd=!odd;
  }
  return odd;
}
export function unpack(line){
  let x=0,z=0;
  const pts=[];
  for(let i=0;i<line.length;i+=2)pts.push([x+=line[i],z+=line[i+1]]);
  return pts;
}

export function lineString(pts,fields={}){
  const at=[0];
  for(let i=1;i<pts.length;i++) at.push(at[i-1]+delta(pts[i],pts[i-1]));
  return {...fields,pts,at,length:at.at(-1)};
}

export function along(line,metres){
  const {pts,at}=line;
  let i=1,j=pts.length-1;
  while(i<j){
    const mid=(i+j)>>1;
    if(at[mid]<metres)i=mid+1;else j=mid;
  }
  const a=pts[i-1],b=pts[i],f=clamp((metres-at[i-1])/(at[i]-at[i-1]||1),0,1);
  return [mix(a[0],b[0],f),mix(a[1],b[1],f),Math.atan2(b[1]-a[1],b[0]-a[0])];
}

export function closest(line,x,z) {
  let d=Infinity,m=0;
  for(let i=1;i<line.pts.length;i++){
    const [u,v]=line.pts[i-1],[a,b]=line.pts[i],dx=a-u,dz=b-v;
    const f=clamp(((x-u)*dx+(z-v)*dz)/(dx*dx+dz*dz||1),0,1);
    const dist=(x-u-dx*f)**2+(z-v-dz*f)**2;
    if(dist<d){d=dist;m=mix(line.at[i-1],line.at[i],f);}
  }
  return {dist:Math.sqrt(d),m,line};
}

export class Grid {
  constructor(size=1000){this.size=size;this.cells=new Map();this.all=[];}
  add(object,pts){
    let x0=Infinity,z0=Infinity,x1=-Infinity,z1=-Infinity;
    for(const [x,z] of pts){
      x0=Math.min(x,x0);x1=Math.max(x,x1);z0=Math.min(z,z0);z1=Math.max(z,z1);
    }
    const box=[x0,z0,x1,z1];
    object.box=box;
    this.all.push(object);
    for(let i=Math.floor(x0/this.size);i<=Math.floor(x1/this.size);i++)
      for(let j=Math.floor(z0/this.size);j<=Math.floor(z1/this.size);j++){
        const key=i*8192+j;
        if(!this.cells.has(key))this.cells.set(key,[]);
        this.cells.get(key).push(object);
      }
    return object;
  }
  near(x,z,r){
    if(r>150000)return this.all;
    const found=new Set();
    for(let i=Math.floor((x-r)/this.size);i<=Math.floor((x+r)/this.size);i++)
      for(let j=Math.floor((z-r)/this.size);j<=Math.floor((z+r)/this.size);j++){
        const cell=this.cells.get(i*8192+j);
        if(!cell)continue;
        for(const v of cell){
          const [a,b,c,d]=v.box;
          if(a<=x+r&&c>=x-r&&b<=z+r&&d>=z-r)found.add(v);
        }
      }
    return [...found];
  }
}

export const offline=typeof document!=='undefined'&&Boolean(document.getElementById('embedded'));
async function resource(name) {
  if(offline){
    const b64=document.getElementById('asset-'+name).textContent.trim();
    const chars=atob(b64);
    const bytes=new Uint8Array(chars.length);
    for(let i=0;i<bytes.length;i++)bytes[i]=chars.charCodeAt(i);
    return new Response(bytes);
  }
  const url=name==='land.json'?'/land.json':'/atlas/layers/'+name;
  const res=await fetch(url);
  if(!res.ok)throw Error('Missing layer '+name);
  return res;
}
async function packed(name){
  const res=await resource(name+'.gz');
  const raw=new Response(res.body.pipeThrough(new DecompressionStream('gzip')));
  return name.endsWith('.bin')?new Uint16Array(await raw.arrayBuffer()):raw.json();
}

export async function schedule(day=''){
  if(offline)return packed('schedule.json');
  const res=await fetch('/api/atlas'+(day?'?day='+encodeURIComponent(day):''));
  const d=await res.json();
  if(!res.ok)throw Error(d.error||'No timetable for this date');
  return d;
}

export async function geography() {
  const [grid,relief,land,rail,cover,water,towns,roads,crossings,bridges]=await Promise.all([
    packed('grid.json'),packed('relief.bin'),resource('land.json').then(r=>r.json()),
    packed('rail.json'),resource('land.png').then(r=>r.blob()).then(blob=>createImageBitmap(blob)),
    packed('water.json'),packed('towns.json'),packed('roads.json'),packed('crossings.json'),
    packed('bridges.json')
  ]);
  if(grid.width*grid.height!==relief.length)throw Error('Incomplete elevation layer');
  const height=(x,z)=>{
    const u=((x/75800+19.5)-grid.west)*grid.samples;
    const v=(grid.north-47.2+z/111100)*grid.samples;
    if(u<0||v<0||u>=grid.width-1||v>=grid.height-1)return 100;
    const i=Math.floor(u),j=Math.floor(v),index=j*grid.width+i;
    const val=n=>relief[n]||100;
    return mix(mix(val(index),val(index+1),u-i),
               mix(val(index+grid.width),val(index+grid.width+1),u-i),v-j);
  };
  const tracks=new Grid(),platforms=new Grid(),signals=new Grid(),lakes=new Grid(5000);
  const ways=new Map(),tunnels=new Grid(),portals=new Grid(),tables=new Grid(),byTable=new Map();
  const raised=new Grid(160);
  const coords=raw=>{
    const pts=[];
    for(let i=0;i<raw.length;i+=2)pts.push([raw[i]*.1,raw[i+1]*.1]);
    return pts;
  };
  for(const [id,kind,service,ref,gauge,power,bridge,tunnel,posted,raw,cover,buffers,bridgeName] of rail.ways){
    const pts=coords(raw);
    const deck=bridges.decks[id],ramp=bridges.ramps[id];
    if(bridge!==Boolean(deck))throw Error('Mismatched railway bridge layer');
    const line=lineString(pts,{id,type:'rail',kind,service,ref,gauge,power,bridge,tunnel,posted,cover,buffers,bridgeName,deck,ramp});
    line.revision=rail.revisions[id];
    if(deck||ramp)raised.add(line,pts);
    if(deck){
      line.danube=bridges.danube.includes(id);
      line.p=along(line,line.length*.5).slice(0,2);
    }
    if(cover)line.center=along(line,line.length*.5).slice(0,2);
    ways.set(id,tracks.add(line,pts));
  }
  // The disused third superstructure has its own outline. Do not put
  // it into the track grid, search results or the timetable.
  const [shellID,outline]=bridges.shell;
  const shell=lineString(coords(outline),{id:shellID,deck:bridges.decks[shellID],danube:true});
  for(const line of ways.values())if(line.deck)
    for(const id of line.deck[3])(ways.get(id).railAbove||=[]).push(line);
  for(const [a,b] of bridges.unresolved){
    (ways.get(a).uncertain||=[]).push(b);
    (ways.get(b).uncertain||=[]).push(a);
  }
  for(const [id,kind,raw] of rail.tables){
    const pts=coords(raw);
    const device=tables.add(lineString(pts,{id,type:'table',kind,connections:[]}),pts);
    const [x0,z0,x1,z1]=device.box;
    device.p=[(x0+x1)/2,(z0+z1)/2];
    device.size=Math.max(x1-x0,z1-z0);
    byTable.set(id,device);
  }
  const streets=new Grid(250),overpasses=new Map(),grade=new Grid(250),junctions=new Grid(250);
  const aprons=new Grid(250);
  for(const [id,width,raw] of bridges.aprons){
    const pts=[],levels=[];
    for(let i=0;i<raw.length;i+=4){
      pts.push([raw[i]/10,raw[i+1]/10]);
      levels.push([raw[i+2],raw[i+3]]);
    }
    aprons.add({id,pts,width,levels},pts);
  }
  for(const [index,[id,x,z,width,h]] of crossings.junctions.entries()){
    const p=[x/10,z/10];
    junctions.add({id,p,width,lift:h/1000,level:bridges.junction[index]},[p]);
  }
  for(const [index,[id,name,kind,width,walk,below,raw]] of crossings.streets.entries()){
    const pts=[],lift=[];
    for(let i=0;i<raw.length;i+=3){
      pts.push([raw[i]/10,raw[i+1]/10]);
      lift.push(raw[i+2]/1000);
    }
    const level=bridges.street[index];
    const street=streets.add(lineString(pts,{id,name,kind,width,walk,below,lift,level}),pts);
    if(below.length){
      street.type='overpass';
      street.p=along(street,street.length*.5).slice(0,2);
      overpasses.set(id,street);
      for(const key of below)(ways.get(key).overpasses||=[]).push(street);
    }
  }
  for(const [id,node,side,kind,way] of crossings.ends){
    const bridge=overpasses.get(id);
    (bridge.ends||=[]).push({node,side,kind,way});
  }
  for(const [id,x,z,angle,width,road,rails,kind] of crossings.grade){
    const p=[x/10,z/10];
    grade.add({id,p,angle,width,road,rails,kind,type:'crossing',lift:bridges.grade[id]},[p]);
  }
  for(const [node,way,end,kind,connections] of rail.terminals){
    const line=ways.get(way);
    const terminal={node,way,end,kind,connections,p:line.pts.at(end?-1:0)};
    (line.ends||=[]).push(terminal);
    for(const [,id] of connections)byTable.get(id)?.connections.push(terminal);
  }
  for(const t of rail.tunnels){
    t.type='tunnel';
    t.lines=t.ways.map(id=>ways.get(id));
    t.pts=t.lines.flatMap(l=>l.pts);
    t.title=t.name||(t.line?'Line '+t.line+' tunnel':'Mapped tunnel');
    t.p=t.portals[0]?.p||t.pts[0];
    t.metres=t.lines.reduce((sum,l)=>sum+l.length,0)/(t.portals[0]?.nodes.length||1);
    t.portals.forEach((portal,i)=>{
      portal.type='portal';portal.tunnel=t;portal.index=i;
      portal.lift=bridges.portals[portal.nodes[0]];
      portals.add(portal,[portal.p]);
    });
    for(const l of t.lines)l.structure=t;
    tunnels.add(t,t.pts);
  }
  for(const [id,ref,raw,edge] of rail.platforms){
    const pts=coords(raw);
    platforms.add(lineString(pts,{id,ref,edge,type:'platform'}),pts);
  }
  for(const [id,lon,lat,kind,form,ref,chain,side,direction,bearing] of rail.signals){
    const p=project(lon,lat);
    signals.add({type:'signal',id,lon,lat,kind,form,ref,chain,side,direction,bearing,p,lift:bridges.signals[id]},[p]);
  }
  for(const ring of water.rings){
    const pts=unpack(ring[0]);
    if(pts.length>2)lakes.add({pts,holes:ring.slice(1).map(unpack)},pts);
  }
  const border=land.hungary.map(p=>project(...p));
  const within=countryMask(border);
  return {tracks,ways,tunnels,portals,tables,byTable,streets,overpasses,grade,junctions,platforms,signals,towns,lakes,cover,border,height,within,roads,raised,shell,aprons,
    water:{west:water.west,north:water.north,pitch:water.pitch}};
}

// Fade the relief into the paper at national scale. Do not invent steep
// mountain walls where a neighbouring country's elevation tiles end.
function countryMask(border){
  const layer=document.createElement('canvas');
  layer.width=1100;layer.height=680;
  const ctx=layer.getContext('2d');
  ctx.filter='blur(3px)';
  ctx.beginPath();
  for(const [x,z] of border)ctx.lineTo(550+x/500,340+z/500);
  ctx.fill();
  const pixels=ctx.getImageData(0,0,1100,680).data;
  return (x,z)=>{
    const u=Math.floor(x/500)+550,v=Math.floor(z/500)+340;
    if(u<0||u>=1100||v<0||v>=680)return 0;
    return pixels[(v*1100+u)*4+3]/255;
  };
}

// An offset from the line tables is placed at the same fraction of the
// matched polyline. It is an estimate, even when the chainage is published.
export function onLink(l,metres,reverse=false){
  const ratio=clamp(metres/l.metres,0,1);
  const p=along(l,l.length*(reverse?1-ratio:ratio));
  if(reverse)p[2]+=Math.PI;
  return p;
}

export function network(data) {
  const stations=new Map(),edges=new Map(),links=new Grid(4000),posts=new Grid();
  const streetStops=new Set(data.streetStops);
  for(const [id,[name,lon,lat,meeting,source,originalLon,originalLat]] of Object.entries(data.stops)){
    const p=project(lon,lat);
    stations.set(id,{id,name,lon,lat,p,meeting,source,originalLon,originalLat,
      type:'station',board:[],links:[],register:data.signals[id]||[],street:streetStops.has(id),reference:data.mapReferences?.[id]});
  }
  for(const [a,b,metres,tracks,basis,evidence,points,section,following,line,tariff,raw,road,documented,trackSource] of data.links){
    const pts=points.map(p=>project(...p)),id=pair(a,b);
    // Keep scheduled calls on the two urban branches. They have no
    // physical track, picking target or route line in this atlas.
    const street=streetStops.has(a)||streetStops.has(b);
    const l=lineString(pts,{a,b,id,type:'link',metres,tracks,basis,evidence,line,tariff,raw,road,documented,trackSource,street});
    edges.set(id,l);
    if(street)continue;
    links.add(l,pts);
    stations.get(a).links.push(l);stations.get(b).links.push(l);
  }
  for(const span of data.spans){
    span.links=span.nodes.slice(1).map((b,i)=>edges.get(pair(span.nodes[i],b)));
    for(const l of span.links)l.span=span;
    span.marks=[];
    const total=span.distances.at(-1);
    for(const rev of [false,true]){
      if(!span.chainages?.length||(rev&&span.mirrored))continue;
      const marks=span.chainages[Number(rev)];
      marks.forEach((value,i)=>{
        if(value==null)return;
        const d=rev?total-span.reverse[i]:span.forward[i];
        if(!(d>=0&&d<=total))return;
        const twin=span.marks.find(m=>m.chain===value&&Math.abs(m.m-d)<.1);
        if(twin){twin.both=true;return;}
        const j=span.distances.findIndex((x,k)=>k>0&&x>=d)-1;
        const l=span.links[j];
        if(l.street)return;
        const p=onLink(l,d-span.distances[j],l.a!==span.nodes[j]);
        const end=(i===0||i===marks.length-1);
        const post=posts.add({id:posts.all.length,type:'post',p,span,m:d,chain:value,rev,
          kind:end?'Station limit':'Block post',link:l},[p]);
        span.marks.push(post);
      });
    }
  }
  const trips=Object.entries(data.trains).map(([id,t])=>{
    t.id=id;t.type='trip';
    t.calls.forEach(([stop,arrival,departure,publicCall],i)=>{
      if(publicCall)stations.get(stop).board.push({t,i,arrival,departure,terminal:i===t.calls.length-1});
    });
    return t;
  });
  const places=[...stations.values()].sort((a,b)=>b.board.length-a.board.length);
  for(const s of places)s.board.sort((a,b)=>a.departure-b.departure);
  return {stations,edges,links,posts,places,trips,data};
}

export function tripPath(net,t){
  const legs=[],calls=[];
  const [first,last]=t.range||[0,t.calls.length-1];
  let total=0;
  t.calls.forEach(([id,arr,dep,published],i)=>{
    if(i<first||i>last)return;
    if(published)calls.push({s:net.stations.get(id),arr,dep,i,at:total});
    if(i===last)return;
    const l=net.edges.get(pair(id,t.calls[i+1][0]));
    legs.push({l,rev:l.a!==id,start:total,end:total+l.metres});
    total+=l.metres;
  });
  return {legs,calls,total,t};
}

export function atDistance(path,m){
  const leg=path.legs.find(r=>m<r.end)||path.legs.at(-1);
  return {leg,p:onLink(leg.l,m-leg.start,leg.rev)};
}
