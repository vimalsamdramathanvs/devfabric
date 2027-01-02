import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { CODE_EXAMPLES, EXAMPLE_CATEGORIES } from './codeExamples';

let host;
let root;

beforeEach(() => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  host = document.createElement('div');
  document.body.appendChild(host);
  root = createRoot(host);
  act(() => root.render(<App />));
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  delete global.IS_REACT_ACT_ENVIRONMENT;
  jest.restoreAllMocks();
});

function select(label, value) {
  const element = host.querySelector(`select[aria-label="${label}"]`);
  act(() => {
    element.value = value;
    element.dispatchEvent(new Event('change', { bubbles: true }));
  });
}

test('provides every category for each supported language', () => {
  for (const language of ['python', 'javascript', 'typescript']) {
    for (const category of EXAMPLE_CATEGORIES) {
      expect(CODE_EXAMPLES.some(item => item.language === language && item.category === category)).toBe(true);
    }
  }
  expect(new Set(CODE_EXAMPLES.map(item => item.id)).size).toBe(CODE_EXAMPLES.length);
});

test('loads the selected example for the current language', () => {
  select('Programming language', 'javascript');
  const groups = [...host.querySelectorAll('select[aria-label="Code examples"] optgroup')];
  expect(groups.map(group => group.label)).toEqual(EXAMPLE_CATEGORIES);
  select('Code examples', 'javascript-data');
  expect(host.querySelector('textarea').value).toBe(CODE_EXAMPLES.find(item => item.id === 'javascript-data').code);
});

test('keeps edited code if replacing it is declined', () => {
  const textarea = host.querySelector('textarea');
  const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
  act(() => {
    setter.call(textarea, 'my edited code');
    textarea.dispatchEvent(new Event('input', { bubbles: true }));
  });
  jest.spyOn(window, 'confirm').mockReturnValue(false);
  select('Code examples', 'python-data');
  expect(window.confirm).toHaveBeenCalled();
  expect(textarea.value).toBe('my edited code');
});
