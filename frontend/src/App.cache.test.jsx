import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';

test('only successful analysis responses are reused', async () => {
  const previousAct = globalThis.IS_REACT_ACT_ENVIRONMENT;
  const previousFetch = globalThis.fetch;
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  globalThis.fetch = jest.fn()
    .mockResolvedValueOnce({ ok: false, status: 503, json: async () => ({ detail: 'Unavailable' }) })
    .mockResolvedValueOnce({ ok: true, json: async () => ({ analysis: 'Example result' }) });
  const container = document.createElement('div');
  document.body.appendChild(container);
  const root = createRoot(container);
  try {
    act(() => root.render(<App />));
    const run = container.querySelector('.btn-primary');
    await act(async () => run.click());
    expect(container.querySelector('[role="alert"]').textContent).toContain('Unavailable');
    await act(async () => run.click());
    expect(container.textContent).toContain('Example result');
    await act(async () => run.click());
    expect(container.textContent).toContain('Example result');
    expect(globalThis.fetch).toHaveBeenCalledTimes(2);
  } finally {
    act(() => root.unmount());
    container.remove();
    globalThis.fetch = previousFetch;
    globalThis.IS_REACT_ACT_ENVIRONMENT = previousAct;
  }
});
