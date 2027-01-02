// Run with node --test tests/atlas.test.mjs (no browser or npm packages).
import test from 'node:test';
import assert from 'node:assert/strict';
import { accessNote, directTrains, readClock } from '../dista/web/atlas/journeys.js';
import { atPoint, evidence, stepAt } from '../dista/web/atlas/route.js';
import { network, tripPath } from '../dista/web/atlas/geography.js';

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
