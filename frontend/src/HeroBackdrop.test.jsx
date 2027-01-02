import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import App from './App';

test('the hero keeps its heading and treats the backdrop as decorative', () => {
  const html = renderToStaticMarkup(<App />);
  expect(html).toContain('class="hero-backdrop" aria-hidden="true"');
  expect(html).toContain('class="hero-content"');
  expect(html).toContain('<h1>DevFabric</h1>');
});
