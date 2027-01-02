const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const css = fs.readFileSync(path.join(__dirname, '../src/App.css'), 'utf8');
const tokens = Object.fromEntries(
  [...css.matchAll(/(--[\w-]+):\s*([^;]+);/g)].map(([, name, value]) => [name.slice(2), value.trim()])
);

function color(value) {
  value = tokens[value] || value;
  if (/^#[\da-f]{6}$/i.test(value)) {
    return [1, 3, 5].map(i => parseInt(value.slice(i, i + 2), 16));
  }
  const match = value.match(/^rgba\(([^)]+)\)$/);
  if (match) return match[1].split(',').map(Number);
  throw new Error(`Unsupported color: ${value}`);
}

function composite(foreground, background) {
  const [r, g, b, alpha = 1] = color(foreground);
  return [r, g, b].map((v, i) => v * alpha + color(background)[i] * (1 - alpha));
}

function luminance(rgb) {
  const linear = rgb.slice(0, 3).map(v => {
    const s = v / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722;
}

function ratio(a, b) {
  const [lo, hi] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (hi + 0.05) / (lo + 0.05);
}

function requireRatio(name, foreground, background, minimum) {
  const actual = ratio(color(foreground), Array.isArray(background) ? background : color(background));
  assert.ok(actual >= minimum, `${name}: ${actual.toFixed(2)}:1 < ${minimum}:1`);
}

test('normal text meets 4.5:1 on the page and control surfaces', () => {
  for (const foreground of ['text', 'muted', 'accent']) {
    for (const background of ['bg', 'surface', 'surface-alt']) {
      requireRatio(`${foreground} on ${background}`, foreground, background, 4.5);
    }
  }
  requireRatio('primary button', '#ffffff', 'green', 4.5);
  requireRatio('primary button hover', '#ffffff', 'green-hover', 4.5);
  requireRatio('provider badge', 'accent', composite('rgba(88, 166, 255, 0.14)', 'surface'), 4.5);
  requireRatio('error message', '#ffaba8', composite('danger-bg', 'surface'), 4.5);
  requireRatio('success message', '#7ee787', composite('success-bg', 'surface'), 4.5);
  requireRatio('active operation description', 'muted', composite('rgba(88, 166, 255, 0.1)', 'bg'), 4.5);
});

test('control boundaries meet 3:1 against adjacent dark surfaces', () => {
  for (const background of ['bg', 'surface', 'surface-alt']) {
    requireRatio(`control border on ${background}`, 'control-border', background, 3);
    requireRatio(`active border on ${background}`, 'accent', background, 3);
  }
});
