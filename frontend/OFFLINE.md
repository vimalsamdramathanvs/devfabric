# Offline UI

Production builds register a Workbox service worker after the page loads.
Workbox precaches the generated app shell and versioned static assets. Once
installation finishes, the UI can be opened or reloaded offline.

API requests remain network-only. Analysis still requires a reachable backend,
and the UI displays its normal request error when the backend is unavailable.
Development builds do not register the worker.

## Updates

A new build changes the precache revisions. The browser installs the updated
worker in the background and normally activates it after existing tabs using
the old worker close. Workbox removes obsolete precache entries on activation.
This avoids forcing an update in the middle of an analysis.

## Verify locally

Run `npm ci` and `npm run build` in `frontend/`, then serve `build/` on
localhost using a static server. Open the page once and wait for the worker to
activate. In browser developer tools, switch to offline mode and reload. The
page should render, while an analysis request should show a connection error.
