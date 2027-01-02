const { test } = require('node:test');
const assert = require('node:assert/strict');
const { addResourceHints } = require('./add-resource-hints.cjs');

test('preloads the emitted entry scripts and styles once', () => {
  const html = '<html><head><script defer="defer" src="/static/js/main.123.js"></script><link href="/static/css/main.456.css" rel="stylesheet"></head></html>';
  const result = addResourceHints(html);
  assert.match(result, /rel="preload" as="script" href="\/static\/js\/main\.123\.js"/);
  assert.match(result, /rel="preload" as="style" href="\/static\/css\/main\.456\.css"/);
  assert.equal(addResourceHints(result), result);
});

test('ignores unrelated links and inline scripts', () => {
  const html = '<html><head><link rel="icon" href="/icon.png"><script>console.log(1)</script></head></html>';
  assert.equal(addResourceHints(html), html);
});
