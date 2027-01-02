import fs from 'fs';
import path from 'path';

const tokens = fs.readFileSync(path.join(__dirname, 'design-tokens.css'), 'utf8');
const appStyles = fs.readFileSync(path.join(__dirname, 'App.css'), 'utf8');

test('defines the requested spacing and typography scales', () => {
  const spaces = [1, 2, 4, 6, 8, 12, 16];
  spaces.forEach((step) => {
    expect(tokens).toContain(`--space-${step}: ${step * 4}px;`);
  });
  const sizes = {
    xs: '0.75rem',
    sm: '0.875rem',
    base: '1rem',
    lg: '1.125rem',
    xl: '1.5rem',
    '2xl': '2rem',
    '3xl': '3rem',
  };
  Object.entries(sizes).forEach(([name, value]) => {
    expect(tokens).toContain(`--text-${name}: ${value};`);
  });
});

test('application styles import and reference defined tokens', () => {
  expect(appStyles).toContain('@import "./design-tokens.css";');
  const references = [...appStyles.matchAll(/var\((--(?:space|text)-[\w-]+)\)/g)];
  expect(references.length).toBeGreaterThan(0);
  references.forEach(([, name]) => expect(tokens).toContain(`${name}:`));
});
