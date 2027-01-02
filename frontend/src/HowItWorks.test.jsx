import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import App from './App';

test('the guide exposes three ordered steps with decorative SVG illustrations', () => {
  const container = document.createElement('div');
  container.innerHTML = renderToStaticMarkup(<App />);
  const section = container.querySelector('[aria-labelledby="how-it-works-title"]');
  expect(section.querySelector('h2').textContent).toBe('How It Works');
  const steps = [...section.querySelectorAll('ol > li')];
  expect(steps.map((step) => step.querySelector('h3').textContent)).toEqual([
    'Enter your code', 'Choose a tool', 'Review the result',
  ]);
  expect(steps.map((step) => step.querySelector('.how-number').textContent)).toEqual(['1', '2', '3']);
  steps.forEach((step) => {
    expect(step.querySelector('.how-illustration').getAttribute('aria-hidden')).toBe('true');
    expect(step.querySelector('svg')).not.toBeNull();
  });
});
