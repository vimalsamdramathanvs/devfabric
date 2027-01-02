import { registerOfflineWorker } from './registerOfflineWorker';

test('registers the worker after load when supported', async () => {
  const original = navigator.serviceWorker;
  const register = jest.fn().mockResolvedValue({});
  Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: { register } });
  const ready = jest.spyOn(document, 'readyState', 'get').mockReturnValue('complete');
  try {
    registerOfflineWorker();
    expect(register).toHaveBeenCalledWith('/service-worker.js');
  } finally {
    ready.mockRestore();
    if (original === undefined) delete navigator.serviceWorker;
    else Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: original });
  }
});

test('does nothing when service workers are unavailable', () => {
  const original = navigator.serviceWorker;
  delete navigator.serviceWorker;
  try {
    expect(() => registerOfflineWorker()).not.toThrow();
  } finally {
    if (original !== undefined) Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: original });
  }
});
