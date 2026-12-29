import test from 'node:test';
import assert from 'node:assert/strict';
import { emptyReason } from '../src/briefState.mjs';

const base = { status: 'ready', total: 0, radar: false, follows: 0, hours: 48 };

test('loading and failure never claim there is no news', () => {
  assert.match(emptyReason({ ...base, status: 'loading' }), /^Loading/);
  assert.match(emptyReason({ ...base, status: 'failed' }), /^Could not load/);
  // A failed refresh that kept earlier stories is an ordinary filter result.
  assert.match(emptyReason({ ...base, status: 'failed', total: 5, hours: 6 }), /wider time window/);
});

test('an empty radar explains itself with and without follows', () => {
  assert.match(emptyReason({ ...base, radar: true }), /^Follow a story/);
  assert.match(emptyReason({ ...base, radar: true, follows: 2 }), /matches what you follow/);
});

test('only advice that can help is given', () => {
  assert.equal(emptyReason({ ...base, total: 3, hours: 1 }), 'No stories from the last hour. Try a wider time window.');
  assert.equal(emptyReason({ ...base, total: 3, category: 'SPORTS' }), 'No stories in sports from the last 48 hours. Try another category.');
  assert.equal(emptyReason({ ...base, total: 3 }), 'No stories from the last 48 hours. Try again later.');
});
