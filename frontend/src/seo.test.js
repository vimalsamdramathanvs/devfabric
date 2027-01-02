import fs from 'fs';
import path from 'path';

const publicFile = (name) => fs.readFileSync(path.join(__dirname, '..', 'public', name), 'utf8');
const origin = 'https://devfabric.vercel.app';

// App.jsx is a single page; tool selections and fragment anchors aren't
// separate routes. API and development documentation are not indexable pages.
test('sitemap is valid XML and lists only the canonical public page', () => {
  const doc = new DOMParser().parseFromString(publicFile('sitemap.xml'), 'application/xml');
  expect(doc.querySelector('parsererror')).toBeNull();
  expect(doc.documentElement.localName).toBe('urlset');
  expect(doc.documentElement.namespaceURI).toBe('http://www.sitemaps.org/schemas/sitemap/0.9');
  const locations = Array.from(doc.getElementsByTagName('loc'), node => node.textContent);
  expect(locations).toEqual([`${origin}/`]);
  expect(doc.getElementsByTagName('url')).toHaveLength(1);
});

test('robots allows the public page/assets and points to the matching sitemap', () => {
  const lines = publicFile('robots.txt').split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  expect(lines).toContain('User-agent: *');
  expect(lines).toContain('Allow: /');
  expect(lines.filter(line => line.startsWith('Disallow:'))).toEqual([
    'Disallow: /api',
    'Disallow: /docs',
    'Disallow: /redoc',
    'Disallow: /openapi.json',
  ]);
  expect(lines.filter(line => line.startsWith('Sitemap:'))).toEqual([`Sitemap: ${origin}/sitemap.xml`]);
});
