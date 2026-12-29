import test from 'node:test';
import assert from 'node:assert/strict';
import { credit, locationQuotes } from '../src/credits.mjs';

const licensed = { articleId: '1', author: 'Ana Ruiz', licence: 'CC BY 2.0', licenceUrl: 'https://creativecommons.org/licenses/by/2.0/' };

test('a licensed report gets its credit, others get nothing', () => {
  assert.deepEqual(credit(licensed), { author: 'Ana Ruiz', licence: 'CC BY 2.0', url: licensed.licenceUrl });
  assert.equal(credit({ ...licensed, author: undefined }).author, '');
  for (const article of [{ author: 'A' }, { ...licensed, licenceUrl: 'javascript:alert(1)' }, {}, undefined]) assert.equal(credit(article), null);
});

test('a quote is shown only when its required credit is complete', () => {
  const evidence = [{ articleId: '1', quote: 'q' }];
  assert.equal(locationQuotes(evidence, [licensed])[0].article, licensed);
  for (const author of ['', '  ', undefined]) assert.deepEqual(locationQuotes(evidence, [{ ...licensed, author }]), []);
  assert.equal(locationQuotes(evidence, [{ articleId: '1' }]).length, 1);
});

test('a quote without its report is not shown', () => {
  for (const reports of [[], undefined, [{ articleId: '2' }]]) assert.deepEqual(locationQuotes([{ articleId: '1', quote: 'q' }], reports), []);
  for (const quote of [{ quote: 'q' }, { articleId: '', quote: 'q' }]) assert.deepEqual(locationQuotes([quote], [{ title: 'No id' }, { articleId: '' }]), []);
  assert.deepEqual(locationQuotes(undefined, undefined), []);
});
