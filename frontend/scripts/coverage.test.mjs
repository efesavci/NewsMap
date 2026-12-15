import test from 'node:test';
import assert from 'node:assert/strict';
import {coverage,inArea} from '../src/coverage.mjs';
test('distance wraps over date line and skips imprecise and unknown locations',()=>{
  const area='25 km @ 10.0000,179.9500';
  const event={lat:10,lon:-179.95};
  assert.ok(inArea(event,area));
  for (const other of [{lat:11},{locationScope:'COUNTRY'},{locationMethod:'unresolved'},{lat:null}])
    assert.equal(inArea({...event,...other},area),false);
  assert.equal(inArea(event,'500 km @ 10.0000,179.9500'),false);
});
test('publisher changes are distinct from excerpt overlap',()=>{
  const excerpt=Array.from({length:60},(_,i)=>'word'+i).join(' ');
  const flags=coverage([{source:'www.a',excerpt},{source:'a',excerpt},{source:'b',excerpt},{source:'c'}]);
  assert.deepEqual(flags.map(f=>f.first),[true,false,true,true]);
  assert.deepEqual(flags.map(f=>f.similar),[undefined,undefined,'a',undefined]);
});
