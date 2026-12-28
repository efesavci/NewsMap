import test from 'node:test';
import assert from 'node:assert/strict';
import { feedLabel, watchFeed } from '../src/feedStatus.mjs';

test('distinguishes check age from story age and load failure', () => {
  assert.equal(feedLabel({state:'OK', ageMinutes:0}), 'Just checked');
  assert.equal(feedLabel({state:'STALE', ageMinutes:49}), 'Delayed · checked 49m ago');
  assert.equal(feedLabel({state:'OVERDUE', ageMinutes:126}), 'Delayed · checked 2h ago');
  assert.equal(feedLabel({state:'OK'}, true), 'Feed unavailable');
  assert.equal(feedLabel({}), 'Status unavailable');
});
test('hidden tabs stop polling and resume once, with cancellation', () => {
  const doc = new EventTarget();
  doc.hidden = true;
  const calls = [];
  const timers = new Set();
  const clock = {
    setInterval(fn, ms) { assert.equal(ms, 60000); timers.add(fn); return fn; },
    clearInterval(fn) { timers.delete(fn); },
  };
  const stop = watchFeed(doc, clock, signal => calls.push(signal));
  const toggle = () => {
    doc.hidden = !doc.hidden;
    doc.dispatchEvent(new Event('visibilitychange'));
  };
  assert.equal(calls.length, 0);
  toggle();
  for (const tick of timers) tick();
  assert.equal(calls.length, 2);
  toggle();
  assert.ok(calls[0].aborted);
  assert.equal(timers.size, 0);
  toggle();
  assert.equal(calls.length, 3);
  stop();
  toggle();
  toggle();
  assert.ok(calls[2].aborted);
  assert.equal(timers.size, 0);
  assert.equal(calls.length, 3);
});
