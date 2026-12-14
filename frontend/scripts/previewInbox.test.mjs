import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

// Run the preview adapter in Node with a browser-like location, storage and archive fetch.
const archive = JSON.parse(await readFile(new URL('../public/preview/nov22.json', import.meta.url), 'utf8'));
const store = new Map();
globalThis.localStorage = {
  getItem: name => store.get(name) ?? null,
  setItem: (name, value) => store.set(name, String(value)),
  removeItem: name => store.delete(name),
};
globalThis.location = new URL('http://localhost/?archive=1');
globalThis.fetch = async url => {
  assert.equal(url, '/preview/nov22.json');
  return { ok: true, json: async () => structuredClone(archive) };
};

let loads = 0;
// A fresh module instance reads saved state again, like a page reload.
async function reload() {
  await import(`../src/previewApi.js?load=${++loads}`);
  const { default: axios } = await import('axios');
  return axios;
}

const inbox = async api => (await api.get('/api/notifications?userId=preview')).data;
const follow = (api, type, value) => api.post('/api/users/preview/follows', { type, value });

test('no follows means an empty inbox', async () => {
  store.clear();
  const api = await reload();
  assert.deepEqual(await inbox(api), { userId: 'preview', unreadCount: 0, notifications: [] });
});

test('followed archive events become dated, deduplicated notifications', async () => {
  store.clear();
  const api = await reload();
  await follow(api, 'LOCATION', 'Nigeria');
  await follow(api, 'CATEGORY', 'ENVIRONMENT');
  await follow(api, 'CATEGORY', 'ENVIRONMENT');
  const { notifications, unreadCount } = await inbox(api);

  const expected = archive.events.filter(event => event.location === 'Nigeria' || event.category === 'ENVIRONMENT');
  assert.ok(expected.length > 1);
  assert.equal(notifications.length, expected.length);
  assert.equal(new Set(notifications.map(item => item.eventId)).size, notifications.length);
  assert.equal(unreadCount, notifications.length);

  for (const item of notifications) {
    const event = archive.events.find(candidate => candidate.id === item.eventId);
    const latest = Math.max(...event.articles.map(article => Date.parse(article.publishTime)));
    assert.equal(item.eventUpdatedAt, new Date(latest).toISOString());
    assert.ok(item.eventUpdatedAt.startsWith('2026-11-2'), 'archive dates are kept, not replaced by today');
    assert.equal(item.priority, new Set(event.sources).size > 1 ? 'HIGH' : 'NORMAL');
    assert.equal(item.title, event.title);
    assert.ok(item.reasons.length >= 1);
    assert.equal(item.readAt, null);
    for (const field of ['notificationId', 'eventId', 'title', 'body', 'priority', 'reasons', 'eventUpdatedAt'])
      assert.ok(field in item, `missing ${field}`);
  }
  const both = notifications.find(item => item.reasons.length === 2);
  if (both) assert.deepEqual(both.reasons, ['Followed location: Nigeria', 'Followed category: ENVIRONMENT']);
  const times = notifications.map(item => Date.parse(item.eventUpdatedAt));
  assert.deepEqual(times, [...times].sort((a, b) => b - a));
});

test('reading one and all persists across reloads', async () => {
  store.clear();
  let api = await reload();
  await follow(api, 'CATEGORY', 'POLITICS');
  const before = await inbox(api);
  assert.ok(before.unreadCount > 2);

  const target = before.notifications[1];
  const afterOne = (await api.post(`/api/notifications/${target.notificationId}/read?userId=preview`)).data;
  assert.equal(afterOne.unreadCount, before.unreadCount - 1);
  const readAt = afterOne.notifications.find(item => item.notificationId === target.notificationId).readAt;
  assert.ok(readAt);

  // Reading again keeps the original read time.
  await api.post(`/api/notifications/${target.notificationId}/read?userId=preview`);
  api = await reload();
  let current = await inbox(api);
  assert.equal(current.unreadCount, before.unreadCount - 1);
  assert.equal(current.notifications.find(item => item.notificationId === target.notificationId).readAt, readAt);

  await assert.rejects(api.post('/api/notifications/preview-missing/read?userId=preview'));

  const afterAll = (await api.post('/api/notifications/read-all?userId=preview')).data;
  assert.equal(afterAll.unreadCount, 0);
  assert.ok(afterAll.notifications.every(item => item.readAt));
  api = await reload();
  current = await inbox(api);
  assert.equal(current.unreadCount, 0);
  assert.equal(current.notifications.length, before.notifications.length);
});

test('muted and important-only follows filter the inbox', async () => {
  store.clear();
  const api = await reload();
  await follow(api, 'CATEGORY', 'POLITICS');
  const all = await inbox(api);
  await api.put('/api/users/preview/follows/notification-level', { type: 'CATEGORY', value: 'POLITICS', notificationLevel: 'IMPORTANT' });
  const important = await inbox(api);
  assert.ok(important.notifications.length < all.notifications.length);
  assert.ok(important.notifications.every(item => item.priority === 'HIGH'));
  await api.put('/api/users/preview/follows/notification-level', { type: 'CATEGORY', value: 'POLITICS', notificationLevel: 'MUTED' });
  assert.equal((await inbox(api)).notifications.length, 0);
});

test('preview inbox never calls a real notification endpoint', async () => {
  store.clear();
  const api = await reload();
  globalThis.fetch = async url => {
    if (url !== '/preview/nov22.json') throw new Error(`Unexpected network call: ${url}`);
    return { ok: true, json: async () => structuredClone(archive) };
  };
  await follow(api, 'CATEGORY', 'WAR');
  await api.post('/api/notifications/read-all?userId=preview');
  assert.equal((await inbox(api)).unreadCount, 0);
});
