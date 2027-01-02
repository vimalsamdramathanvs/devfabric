import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import App from './App';

test('the header and footer pair the decorative mark with the wordmark', () => {
  const html = renderToStaticMarkup(<App />);
  expect(html.match(/class="brand-mark"/g)).toHaveLength(2);
  expect(html.match(/alt=""/g)).toHaveLength(2);
  expect(html.match(/media="\(prefers-color-scheme: light\)"/g)).toHaveLength(2);
  expect(html).toContain('<span>DevFabric</span>');
});
