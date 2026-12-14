import test from 'node:test';
import assert from 'node:assert/strict';
import { inboxBrief } from '../src/components/inboxBrief.mjs';

test('empty or invalid dates do not create a briefing', () => {
  for (const items of [[], [{ eventUpdatedAt: null }, { eventUpdatedAt: 'bad' }]]) {
    assert.deepEqual(inboxBrief(items), { day: null, items: [], priority: 0, unread: 0 });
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

test('unread count excludes older days and follows read state without hiding updates', () => {
  const update = day => ({ eventUpdatedAt: new Date(2026, 10, day, 12).toISOString() });
  const inbox = [update(21), update(22), { ...update(22), readAt: '2026-11-23T12:00:00Z' }];
  assert.equal(inboxBrief(inbox).unread, 1);
  inbox[1].readAt = '2026-11-23T12:00:00Z';
  const brief = inboxBrief(inbox);
  assert.equal(brief.unread, 0);
  assert.equal(brief.items.length, 2);
});

test('UTC midnight does not determine the briefing day', () => {
  const items = ['2026-11-21T23:59:00Z', '2026-11-22T00:01:00Z'].map(eventUpdatedAt => ({ eventUpdatedAt }));
  const sameDay = new Date(items[0].eventUpdatedAt).getDate() === new Date(items[1].eventUpdatedAt).getDate();
  assert.equal(inboxBrief(items).items.length, sameDay ? 2 : 1);
});
