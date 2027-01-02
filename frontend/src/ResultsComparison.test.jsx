import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ResultsComparison, { compareLines } from './ResultsComparison';

test('aligns changed lines while preserving unchanged lines', () => {
  const rows = compareLines('def f():\n    return 1', 'def f():\n    return 2');
  expect(rows[0].map(cell => cell.kind)).toEqual(['same', 'same']);
  expect(rows[1].map(cell => cell.kind)).toEqual(['removed', 'added']);
});

test('renders unchanged code and safe syntax highlighting', () => {
  const html = renderToStaticMarkup(<ResultsComparison before="return '<tag>'" after="return '<tag>'" />);
  expect(html).toContain('No line changes detected');
  expect(html).toContain('compare-token-keyword');
  expect(html).not.toContain('<tag>');
});

test('handles missing revisions and large inputs', () => {
  expect(renderToStaticMarkup(<ResultsComparison before="x" after={null} />)).toContain('No revised code');
  const lines = Array.from({ length: 1100 }, (_, i) => String(i)).join('\n');
  expect(compareLines(lines, lines).every(row => row.every(cell => cell.kind === 'same'))).toBe(true);
});
