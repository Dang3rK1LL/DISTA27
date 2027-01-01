// Run with node --test tests/atlas.test.mjs (no browser or npm packages).
import test from 'node:test';
import assert from 'node:assert/strict';
import { accessNote, directTrains, readClock } from '../dista/web/atlas/journeys.js';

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
