// Run with node --test tests/atlas.test.mjs (no browser or npm packages).
import test from 'node:test';
import assert from 'node:assert/strict';
import { accessNote, directTrains, readClock } from '../dista/web/atlas/journeys.js';
import { atPoint, evidence, linkGrades, spanMarks, stepAt } from '../dista/web/atlas/route.js';
import { network, tripPath } from '../dista/web/atlas/geography.js';
import { find } from '../dista/web/atlas/search.js';
import { surroundings } from '../dista/web/atlas/features.js';
import { MapView } from '../dista/web/atlas/view.js';

test('urban calls stay in the timetable but have no selectable railway',()=>{
  const places={A:['Tram stop',19,47],B:['Junction',19.01,47],C:['Station',19.02,47]};
  const t={calls:[['A',0,0,1],['B',60,60,1],['C',140,140,1]]};
  const net=network({stops:places,trains:{id:t},signals:{},spans:[],streetStops:['A'],
    links:[['A','B'],['B','C']].map(([a,b])=>[a,b,800,1,'','',[a,b].map(s=>places[s].slice(1))])});
  assert.deepEqual(net.links.all.map(l=>l.id),['B|C']);
  assert.equal(net.stations.get('A').links.length,0);
  assert.equal(net.stations.get('A').board.length,1);
  const path=tripPath(net,t);
  assert.deepEqual(path.legs.map(r=>r.l.street),[true,false]);
  assert.equal(path.calls.length,3);
  assert.equal(path.total,1600);
});

test('direct trains use call order, boarding restrictions and service-day times',()=>{
  const from={id:'A',board:[]},to={id:'B'};
  const departure=readClock('24:09');
  const t={calls:[
    ['A',departure,departure,1],['B',null,null,0],['A',departure+500,departure+590,1],
    ['B',departure+900,departure+900,1],['B',departure+1200,departure+1200,1]
  ],access:{0:[1,0,50],2:[3,3,150],3:[0,1,160],4:[0,0,200]}};
  from.board=[{t,i:0,departure},{t,i:2,departure:departure+590}];
  const [match]=directTrains(from,to,readClock('23:59'));
  assert.ok(match);
  assert.deepEqual([match.i,match.j,match.stops],[2,4,1]);
  assert.equal(accessNote(t,2),'Request stop');
  assert.equal(directTrains(from,to,readClock('24:20')).length,0);
  assert.equal(readClock('24:60'),null);
  assert.equal(readClock('07:05'),25500);
});

test('same train names never create an invented connection',()=>{
  const t1={name:'Z30',calls:[['A',0,0,1],['X',60,60,1]]};
  const t2={name:'Z30',calls:[['X',90,90,1],['B',130,130,1]]};
  assert.deepEqual(directTrains({id:'A',board:[{t:t1,i:0,departure:0}]},
    {id:'B',board:[{t:t2,i:1,departure:130}]},0),[]);
});

test('Déli and Kelenföld have two measured blocks in the opposite order on return',()=>{
  const marks=[1863,2578,3520].map(m=>({chain:m,m}));
  const span={nodes:['3639','3640'],distances:[0,4100],basis:'posts',marks,
    forward:[1863,2578,3520],reverse:[580,1522,2237],
    chainages:[[1863,2578,3520],[3520,2578,1863]]};
  const l={a:'3639',b:'3640',metres:4100,span};
  const path=rev=>({calls:[],legs:[{l,rev,start:0,end:4100}]});
  const out=evidence(path(false)),back=evidence(path(true));
  assert.deepEqual(out.blocks.map(b=>b.metres),[715,942]);
  assert.deepEqual(back.blocks.map(b=>b.metres),[942,715]);
  assert.equal(stepAt(out.posts,1900,1).at,2578);
  assert.equal(stepAt(back.posts,1522,-1).at,580);
  assert.equal(out.posts[1].item,back.posts[1].item);
  assert.equal(atPoint(path(false),out,path(false).legs[0],250).block,undefined);
  span.mirrored=true;
  assert.deepEqual(evidence(path(true)).posts,[]);
});

test('a grade reverses sign, an unknown interval stays empty and no signal is inferred',()=>{
  const l={a:'A',b:'B',metres:1500,road:{slopes:[[200,500,6,'page','url']]}};
  const path={calls:[],legs:[{l,rev:true,start:0,end:1500}]};
  const marks=evidence(path);
  const point=m=>atPoint(path,marks,path.legs[0],m);
  assert.equal(point(1150).grade.grade,-6);
  assert.equal(point(100).grade,undefined);
  assert.equal(point(1300).grade,undefined);
  assert.equal(marks.posts.length,0);
});

test('a span lists the same published marks from either end',()=>{
  const marks=[1863,2578,3520].map(m=>({chain:m,m}));
  const span={nodes:['3639','3640'],distances:[0,4100],basis:'posts',marks,
    forward:[1863,2578,3520],reverse:[580,1522,2237],
    chainages:[[1863,2578,3520],[3520,2578,1863]]};
  assert.deepEqual(spanMarks(span,false).map(r=>r.length),[null,715,942]);
  const back=spanMarks(span,true);
  assert.deepEqual(back.map(r=>r.length),[null,942,715]);
  assert.equal(back[1].post,marks[1]);
  assert.equal(back[1].estimated,false);
  assert.deepEqual(spanMarks({...span,mirrored:true},true),[]);
  assert.equal(spanMarks({...span,basis:'assumed'},false)[1].estimated,true);
});

test('link grades run from the chosen station',()=>{
  const l={metres:1500,road:{slopes:[[200,500,6,'page','url'],[700,900,-2,'page','url']]}};
  assert.deepEqual(linkGrades(l,true).map(g=>[g.from,g.to,g.grade]),[[600,800,2],[1000,1300,-6]]);
  assert.deepEqual(linkGrades({metres:10},false),[]);
});

test('search ignores accents and puts an exact name first',()=>{
  const place=(id,name)=>({id,name,board:[],p:[0,0]});
  const net={places:[place('1','Győrszabadhegy'),place('2','Győr'),place('3','Vámosgyörk')],
    trips:[{id:'a',name:'Z301'},{id:'b',name:'Z30'}]};
  const geo={tunnels:{all:[{name:'Kis-Gellért-hegyi alagút',title:'x'},{title:'Mapped tunnel'}]},
    tables:{all:[{id:7,kind:'turntable',p:[9,0]},{id:8,kind:'turntable',p:[1,0]}]},overpasses:new Map()};
  assert.deepEqual(find(net,geo,' GYOR ',[0,0]).stations.map(s=>s.id),['2','1','3']);
  assert.deepEqual(find(net,geo,'z30',[0,0]).trains.map(t=>t.id),['b','a']);
  assert.equal(find(net,geo,'gellert',[0,0]).tunnels.length,1);
  assert.deepEqual(find(net,geo,'turntable',[0,0]).tables.map(t=>t.id),[8,7]);
  assert.equal(find(net,geo,'',[0,0]).stations.length,3);
});

test('equipment near a station keeps its type and distance limits',()=>{
  const grid=items=>({near:()=>items});
  const far={type:'overpass',p:[751,0]},bridge={type:'overpass',p:[300,0]};
  const geo={tunnels:grid([]),streets:grid([{pts:[]},far,bridge]),tables:grid([{p:[1400,0]}]),
    signals:grid([{form:'light',p:[90,0]},{form:'',p:[10,0]},{form:'light',p:[20,0]}])};
  const found=surroundings(geo,{p:[0,0],links:[]});
  assert.deepEqual(found.bridges,[bridge]);
  assert.equal(found.tables.length,1);
  assert.deepEqual(found.signals.map(s=>s.p[0]),[20,90]);
});

test('covered edges move the camera centre and a clear view restores it',()=>{
  const view={inset:{left:0,right:0,top:0,bottom:0},clear:false,invalidate(){}};
  const layout=inset=>MapView.prototype.layout.call(view,inset);
  layout({left:400,bottom:200,top:60});
  assert.deepEqual([view.offset,view.lift],[200,70]);
  view.clear=true;layout();
  assert.deepEqual([view.offset,view.lift],[0,0]);
});
