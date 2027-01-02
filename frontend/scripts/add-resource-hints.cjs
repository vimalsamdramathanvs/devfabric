const fs = require('node:fs');
const path = require('node:path');

/** Add hints for the actual hashed entry assets emitted by Create React App. */
function addResourceHints(html) {
  const hints = [];
  for (const tag of html.match(/<script\b[^>]*\bsrc="[^"]+"[^>]*>|<link\b[^>]*>/gi) || []) {
    const script = /^<script\b/i.test(tag);
    const stylesheet = /^<link\b/i.test(tag) && /\brel="stylesheet"/i.test(tag);
    const url = tag.match(script ? /\bsrc="([^"]+)"/i : /\bhref="([^"]+)"/i)?.[1];
    if (!url || (!script && !stylesheet)) continue;
    const hint = `<link rel="preload" as="${script ? 'script' : 'style'}" href="${url}">`;
    if (!html.includes(hint)) hints.push(hint);
  }
  if (!hints.length) return html;
  return html.replace(/<script\b|<link\b/i, match => hints.join('') + match);
}

if (require.main === module) {
  const file = path.join(__dirname, '../build/index.html');
  fs.writeFileSync(file, addResourceHints(fs.readFileSync(file, 'utf8')));
}

module.exports = { addResourceHints };
