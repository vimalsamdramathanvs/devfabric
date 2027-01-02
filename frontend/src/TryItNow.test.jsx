import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import TryItNow from './TryItNow';
import App from './App';

test('shows the value proposition, trust indicators and tool link', () => {
  const html = renderToStaticMarkup(<TryItNow />);
  expect(html).toContain('Put your code to work');
  expect(html).toContain('No signup required');
  expect(html).toContain('Local analysis available');
  expect(html).toContain('href="#operations"');
});

test('links to an existing focusable operation chooser', () => {
  const html = renderToStaticMarkup(<App />);
  expect(html).toContain('id="operations" tabindex="-1"');
  expect(html).toContain('href="#operations"');
});
