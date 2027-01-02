import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ResultsPanel from './ResultsPanel';

test('renders explanation and suggestions', () => {
  const html = renderToStaticMarkup(
    <ResultsPanel
      resultType="explain"
      response={{ analysis: 'Explanation', suggestions: ['Add a test'], metadata: {} }}
      onError={() => {}}
    />
  );
  expect(html).toContain('Explanation');
  expect(html).toContain('Add a test');
  expect(html).toContain('Local Static Analyzer');
});

test('renders generated tests and an empty debug result', () => {
  const tests = renderToStaticMarkup(
    <ResultsPanel resultType="generate-tests" response={{ tests: ['test code'], count: 1 }} />
  );
  const debug = renderToStaticMarkup(
    <ResultsPanel resultType="debug" response={{ count: 0 }} />
  );
  expect(tests).toContain('test code');
  expect(debug).toContain('No obvious static bugs');
});
