import React from 'react';
import { createRoot } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import PullToRefresh from './PullToRefresh';

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

function dispatchTouch(element, type, clientX, clientY) {
  const touch = { clientX, clientY };
  const event = new Event(type, { bubbles: true, cancelable: true });
  Object.defineProperty(event, 'touches', {
    value: type === 'touchend' || type === 'touchcancel' ? [] : [touch],
  });
  element.dispatchEvent(event);
}

describe('PullToRefresh', () => {
  let container;
  let root;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
  });

  it('triggers onRefresh when pulled past threshold and released', () => {
    const onRefresh = jest.fn();

    act(() => {
      root.render(
        <PullToRefresh onRefresh={onRefresh} threshold={50}>
          <div className="child">Results</div>
        </PullToRefresh>
      );
    });

    const ptrContainer = container.querySelector('.ptr-container');

    act(() => {
      dispatchTouch(ptrContainer, 'touchstart', 100, 100);
      dispatchTouch(ptrContainer, 'touchmove', 100, 220); // 120 * 0.5 = 60 >= 50
    });

    expect(container.textContent).toContain('Release to refresh');

    act(() => {
      dispatchTouch(ptrContainer, 'touchend', 100, 220);
    });

    expect(onRefresh).toHaveBeenCalledTimes(1);
  });

  it('does not trigger onRefresh when pulled below threshold', () => {
    const onRefresh = jest.fn();

    act(() => {
      root.render(
        <PullToRefresh onRefresh={onRefresh} threshold={64}>
          <div className="child">Results</div>
        </PullToRefresh>
      );
    });

    const ptrContainer = container.querySelector('.ptr-container');

    act(() => {
      dispatchTouch(ptrContainer, 'touchstart', 100, 100);
      dispatchTouch(ptrContainer, 'touchmove', 100, 160); // 60 * 0.5 = 30 < 64
    });

    expect(container.textContent).toContain('Pull down to refresh');

    act(() => {
      dispatchTouch(ptrContainer, 'touchend', 100, 160);
    });

    expect(onRefresh).not.toHaveBeenCalled();
  });

  it('ignores primarily horizontal gestures', () => {
    const onRefresh = jest.fn();

    act(() => {
      root.render(
        <PullToRefresh onRefresh={onRefresh} threshold={40}>
          <div className="child">Results</div>
        </PullToRefresh>
      );
    });

    const ptrContainer = container.querySelector('.ptr-container');

    act(() => {
      dispatchTouch(ptrContainer, 'touchstart', 50, 100);
      dispatchTouch(ptrContainer, 'touchmove', 200, 190); // deltaX=150 > deltaY=90
      dispatchTouch(ptrContainer, 'touchend', 200, 190);
    });

    expect(onRefresh).not.toHaveBeenCalled();
  });

  it('does not trigger when an inner scrollable child is scrolled down', () => {
    const onRefresh = jest.fn();

    act(() => {
      root.render(
        <PullToRefresh onRefresh={onRefresh} threshold={40}>
          <div className="scrollable">Results</div>
        </PullToRefresh>
      );
    });

    const scrollable = container.querySelector('.scrollable');
    Object.defineProperty(scrollable, 'scrollTop', { value: 25, configurable: true });

    act(() => {
      dispatchTouch(scrollable, 'touchstart', 100, 100);
      dispatchTouch(scrollable, 'touchmove', 100, 220);
      dispatchTouch(scrollable, 'touchend', 100, 220);
    });

    expect(onRefresh).not.toHaveBeenCalled();
  });

  it('shows refreshing state and ignores new pulls while refreshing', () => {
    const onRefresh = jest.fn();

    act(() => {
      root.render(
        <PullToRefresh onRefresh={onRefresh} refreshing={true}>
          <div className="child">Results</div>
        </PullToRefresh>
      );
    });

    expect(container.textContent).toContain('Refreshing results...');

    const ptrContainer = container.querySelector('.ptr-container');
    act(() => {
      dispatchTouch(ptrContainer, 'touchstart', 100, 100);
      dispatchTouch(ptrContainer, 'touchmove', 100, 260);
      dispatchTouch(ptrContainer, 'touchend', 100, 260);
    });

    expect(onRefresh).not.toHaveBeenCalled();
  });
});
