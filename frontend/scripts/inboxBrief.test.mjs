import test from 'node:test';
import assert from 'node:assert/strict';
import { inboxBrief } from '../src/components/inboxBrief.mjs';

test('empty or invalid dates do not create a briefing', () => {
  for (const items of [[], [{ eventUpdatedAt: null }, { eventUpdatedAt: 'bad' }]]) {
    assert.deepEqual(inboxBrief(items), { day: null, items: [], priority: 0 });
  }
});

test('latest local day, priority then recency, preserving the full inbox', () => {
  const update = (day, hour, priority = 'NORMAL') => ({
    eventUpdatedAt: new Date(2026, 10, day, hour).toISOString(), priority,
  });
  const old = update(21, 23, 'HIGH');
  const first = update(22, 0, 'HIGH');
  const last = update(22, 19);
  const middle = update(22, 12);
  const inbox = Object.freeze([middle, old, last, first]);
  const brief = inboxBrief(inbox);
  assert.equal(brief.day.getDate(), 22);
  assert.equal(brief.priority, 1);
  assert.deepEqual(brief.items, [first, last, middle]);
});
