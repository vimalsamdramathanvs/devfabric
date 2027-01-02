/* eslint-disable no-restricted-globals */
import { createHandlerBoundToURL, precacheAndRoute } from 'workbox-precaching';
import { NavigationRoute, registerRoute } from 'workbox-routing';

// Workbox revisions the build assets and removes obsolete entries on activation.
precacheAndRoute(self.__WB_MANIFEST);

const base = (process.env.PUBLIC_URL || '').replace(/\/$/, '');
const appShell = createHandlerBoundToURL(`${base}/index.html`);
registerRoute(new NavigationRoute(appShell, {
  denylist: [/^\/api(?:\/|$)/],
}));
