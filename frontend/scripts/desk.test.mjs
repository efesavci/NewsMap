import test from 'node:test';
import assert from 'node:assert/strict';
import {save, defaults, previousVisit, updated, clearDesk} from '../src/desk.mjs';
const m = new Map();
globalThis.localStorage = {getItem:k=>m.get(k), setItem:(k,v)=>m.set(k,v), removeItem:k=>m.delete(k)};
test('settings are isolated and validated',()=>{
  save('a','defaults',{map:'2d',view:'RADAR',hours:6});
  assert.deepEqual(defaults('a'),{map:'2d',view:'RADAR',hours:6});
  save('b','defaults',{map:'bad',hours:99});
  assert.deepEqual(defaults('b'),{map:'3d',view:'WORLD',hours:48});
});
test('visits are scoped and future clocks ignored',()=>{
  save('a','WORLD',100);
  assert.equal(previousVisit('a','RADAR',101),null);
  assert.equal(previousVisit('a','WORLD',90),null);
  assert.equal(previousVisit('a','WORLD',101),100);
  assert.equal(previousVisit('b','WORLD',101),null);
  clearDesk('a');
  assert.equal(previousVisit('a','WORLD',101),null);
});
test('one result per story with fresh reports',()=>{
  const story = {articles:[{timestamp:99},{timestamp:101},{timestamp:102}]};
  assert.deepEqual(updated([story],null),[]);
  assert.deepEqual(updated([story],100),[story]);
  assert.deepEqual(updated([story],102),[]);
});
test('blocked storage is nonfatal',()=>{
  delete globalThis.localStorage;
  assert.equal(save('a','WORLD',1),false);
  assert.equal(defaults('a').hours,48);
});
