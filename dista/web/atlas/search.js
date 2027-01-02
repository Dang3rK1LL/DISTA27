// One lookup for everything the atlas can open by name or number. Accents
// and capitals are optional, so "gyor" finds Győr.
import {delta} from './geography.js';
import {clean} from './journeys.js';
import {bridgeName,roadKind,tableName,tunnelTitle} from './features.js';

export function find(net,geo,text,centre){
  const term=clean(text);
  if(!term)return {stations:net.places.slice(0,6),trains:[],tunnels:[],tables:[],bridges:[]};
  const nearest=items=>items.sort((a,b)=>delta(a.p,centre)-delta(b.p,centre));
  const starts=s=>Number(clean(s.name).startsWith(term));
  const stations=net.places.filter(s=>s.id===term||clean(s.name).includes(term))
    .sort((a,b)=>Number(clean(b.name)===term)-Number(clean(a.name)===term)||starts(b)-starts(a));
  const trains=net.trips.filter(t=>t.id===term||clean(t.name).includes(term))
    .sort((a,b)=>Number(clean(b.name)===term)-Number(clean(a.name)===term)).slice(0,15);
  const tunnels=geo.tunnels.all.filter(t=>(t.record||t.name)&&
    clean(tunnelTitle(t)+' '+t.title+' tunnel alagút').includes(term)).slice(0,7);
  const tables=nearest(geo.tables.all.filter(t=>String(t.id)===term||
    clean(tableName(t)+' '+(t.kind==='turntable'?'fordítókorong':'tolópad')).includes(term)));
  const bridges=term.length<3?[]:nearest([...geo.overpasses.values()].filter(t=>String(t.id)===term||
    clean(bridgeName(t)+' '+roadKind(t)+' felüljáró').includes(term))).slice(0,20);
  return {stations:stations.slice(0,trains.length?6:14),trains,tunnels,tables,bridges};
}
