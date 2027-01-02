import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import FeaturesSection from './FeaturesSection';

let container;
let root;
let observer;
const previousObserver = window.IntersectionObserver;
const previousMatchMedia = window.matchMedia;

beforeEach(() => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
  window.matchMedia = jest.fn().mockReturnValue({ matches: false });
  window.IntersectionObserver = class {
    constructor(callback) {
      this.callback = callback;
      this.observe = jest.fn();
      this.unobserve = jest.fn();
      this.disconnect = jest.fn();
      observer = this;
    }
  };
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  window.IntersectionObserver = previousObserver;
  window.matchMedia = previousMatchMedia;
  delete global.IS_REACT_ACT_ENVIRONMENT;
});

test('renders three selectable features and reveals cards when they intersect', () => {
  const onSelect = jest.fn();
  act(() => root.render(<FeaturesSection onSelect={onSelect} />));
  const cards = [...container.querySelectorAll('.feature-card')];
  expect(cards).toHaveLength(3);
  expect(observer.observe).toHaveBeenCalledTimes(3);
  observer.callback([{ target: cards[0], isIntersecting: true }]);
  expect(cards[0].classList.contains('is-visible')).toBe(true);
  expect(observer.unobserve).toHaveBeenCalledWith(cards[0]);
  act(() => container.querySelector('[aria-label="Open Bug Detection"]').click());
  expect(onSelect).toHaveBeenCalledWith('debug');
});

test('keeps cards visible when reduced motion is requested', () => {
  window.matchMedia.mockReturnValue({ matches: true });
  act(() => root.render(<FeaturesSection onSelect={jest.fn()} />));
  expect(container.querySelector('.features-grid').dataset.reveal).toBeUndefined();
  expect(container.querySelectorAll('.feature-action')).toHaveLength(3);
});
