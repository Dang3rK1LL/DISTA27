// Names and neighbours of mapped features. Everything here is a question
// about the map. Proximity never assigns a signal or a track to a train.
import {along,closest,delta} from './geography.js';

const sorted=(items,p)=>items.sort((a,b)=>delta(a.p,p)-delta(b.p,p));
export const lineName=l=>l.line?'Line '+l.line:'Rail link';
export function trackName(l){
  const n=l.documented||l.tracks;
  return n+' track'+(n>1?'s':'')+(l.documented?'':' est.');
}
export const tunnelTitle=t=>t.name||t.record?.section||t.title;
export const tableName=t=>t.kind==='turntable'?'Turntable':'Transfer table';
const footways=['footway','steps','corridor','pedestrian','path'];
export const roadKind=t=>footways.includes(t.kind)?'Footbridge':t.kind==='cycleway'?'Cycle bridge':'Road bridge';
export const bridgeName=t=>t.name||roadKind(t);
export function railName(t){
  if(t.type==='platform')return (t.edge?'Platform edge':'Platform')+(t.ref?' '+t.ref:'');
  if(t.bridge)return t.bridgeName||'Railway bridge';
  if(t.cover)return t.cover==='building_passage'?'Building passage':'Covered track';
  const kinds={narrow_gauge:'Narrow-gauge track',rail:'Railway track'};
  return (kinds[t.kind]||'Track')+(t.ref?', line '+t.ref:'');
}

export function alongLink(geo,l){
  const [x0,z0,x1,z1]=l.box;
  const candidates=geo.tunnels.near((x0+x1)/2,(z0+z1)/2,Math.max(x1-x0,z1-z0)/2+50);
  return candidates.filter(t=>t.record&&t.portals.every(q=>closest(l,...q.p).dist<38));
}
export function nearbyLinks(net,line){
  const p=along(line,line.length*.5).slice(0,2);
  return net.links.near(...p,230).map(l=>({l,d:closest(l,...p).dist}))
    .filter(q=>q.d<230).sort((a,b)=>a.d-b.d).slice(0,4).map(q=>q.l);
}
export function surroundings(geo,s){
  const near=(grid,r,test)=>sorted(grid.near(...s.p,r).filter(q=>test(q)&&delta(q.p,s.p)<=r),s.p);
  return {
    tunnels:[...new Set(s.links.flatMap(l=>alongLink(geo,l)))],
    bridges:near(geo.streets,750,t=>t.type==='overpass'),
    tables:near(geo.tables,1500,()=>true),
    signals:near(geo.signals,750,q=>q.form)
  };
}
