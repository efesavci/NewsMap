import test from 'node:test';
import assert from 'node:assert/strict';
import { accountData } from '../src/accountData.mjs';

test('preview blocks both operations before contacting the backend', async () => {
  const api = accountData({}, '', true);
  await assert.rejects(api.download(), /preview/);
  await assert.rejects(api.remove('test'), /preview/);
});

test('export preserves original JSON and rejects a login page or wrong format', async () => {
  let data = '{"format":"newsmap-account-export-v1","data":{"id":9007199254740993}}';
  const api = accountData({ get: async url => {
    assert.equal(url, '/api/account/export');
    return { data };
  } }, '', false);
  assert.equal(await (await api.download()).text(), data);
  data = '<html>';
  await assert.rejects(api.download());
  data = '{}';
  await assert.rejects(api.download());
});

test('delete sends only the password in the body and requires 204', async () => {
  let status = 200;
  const api = accountData({ delete: async (url, options) => {
    assert.equal(url, '/api/account');
    assert.deepEqual(options, { data: { password: ' test ' } });
    return { status };
  } }, '', false);
  await assert.rejects(api.remove(''), /required/);
  await assert.rejects(api.remove(' test '), /unconfirmed/);
  status = 204;
  await api.remove(' test ');
});
