import test from 'node:test';
import assert from 'node:assert/strict';
import { byTime, matchText, reportTime } from '../src/reportText.mjs';

const at = { now: Date.parse('2026-12-31T22:30:00Z'), locale: 'en-GB', timeZone: 'Europe/Istanbul' };

test('the year appears only when it differs from the reader\'s current year', () => {
  // In Istanbul it is already 2027.
  assert.match(reportTime('2026-12-31T20:00:00Z', at).label, /2026/);
  assert.doesNotMatch(reportTime('2026-12-31T21:30:00Z', at).label, /202\d/);
  assert.match(reportTime('2026-12-31T21:30:00Z', at).label, /1 Jan.*00:30/);
  assert.match(reportTime('2026-12-31T21:30:00Z', at).full, /GMT\+3|TRT/);
});

test('a missing or malformed date is named, never "Invalid Date" or 1970', () => {
  for (const value of [null, undefined, '', 'soon', NaN]) assert.equal(reportTime(value, at).label, 'Date not given');
});

test('undated reports go last', () => {
  const ids = list => byTime(list).map(report => report.id);
  assert.deepEqual(ids([{ id: 'x', timestamp: NaN }, { id: 'b', timestamp: 2 }, { id: 'y' }, { id: 'a', timestamp: 1 }]), ['a', 'b', 'x', 'y']);
  assert.deepEqual(byTime(undefined), []);
});

test('a missing score is not shown as zero', () => {
  assert.equal(matchText({ matchScore: 0.87, matchSignals: {} }), '87% event match');
  assert.equal(matchText({ matchScore: 1, matchSignals: { seed: 1 } }), 'Initial cluster report');
  assert.equal(matchText({ matchSignals: null }), '');
});
