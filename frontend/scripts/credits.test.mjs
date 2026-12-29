import test from 'node:test';
import assert from 'node:assert/strict';
import { credit } from '../src/credits.mjs';

test('licensed publishers get their author and licence, others get nothing', () => {
  assert.deepEqual(credit({ source: 'www.scidev.net', author: 'Ana Ruiz' }),
    { author: 'Ana Ruiz', licence: 'CC BY 2.0', url: 'https://creativecommons.org/licenses/by/2.0/' });
  assert.equal(credit({ source: 'oc-media.org' }).author, '');
  for (const article of [{ source: 'www.theguardian.com', author: 'A' }, {}, undefined]) assert.equal(credit(article), null);
});
