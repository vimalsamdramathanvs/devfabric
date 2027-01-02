import { createResponseCache, responseCacheKey } from './responseCache';

test('entries expire at the TTL without extending it on access', () => {
  let time = 100;
  const cache = createResponseCache({ ttlMs: 10, now: () => time });
  cache.set('key', 'value');
  time = 109;
  expect(cache.get('key')).toBe('value');
  time = 110;
  expect(cache.get('key')).toBeUndefined();
});

test('cache is bounded and evicts the least recently used entry', () => {
  const cache = createResponseCache({ maxEntries: 2 });
  cache.set('a', 1);
  cache.set('b', 2);
  cache.get('a');
  cache.set('c', 3);
  expect(cache.get('b')).toBeUndefined();
  expect(cache.get('a')).toBe(1);
  expect(cache.get('c')).toBe(3);
  cache.clear();
  expect(cache.get('a')).toBeUndefined();
});

test('keys distinguish endpoints and every payload field', () => {
  const payload = { code: 'print(1)', language: 'python', context: '' };
  const key = responseCacheKey('/explain', payload);
  expect(responseCacheKey('/explain', { ...payload })).toBe(key);
  expect(responseCacheKey('/debug', payload)).not.toBe(key);
  for (const change of [{ code: 'print(2)' }, { language: 'javascript' }, { context: 'demo' }]) {
    expect(responseCacheKey('/explain', { ...payload, ...change })).not.toBe(key);
  }
});
