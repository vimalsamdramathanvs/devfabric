export function registerOfflineWorker() {
  if (!('serviceWorker' in navigator)) return;

  const register = () => {
    const base = (process.env.PUBLIC_URL || '').replace(/\/$/, '');
    navigator.serviceWorker.register(`${base}/service-worker.js`).catch((error) => {
      console.warn('Offline UI registration failed:', error);
    });
  };

  if (document.readyState === 'complete') {
    register();
  } else {
    window.addEventListener('load', register, { once: true });
  }
}
