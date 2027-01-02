# Frontend bundle analysis

From `frontend/`, install dependencies and generate the production build:

```sh
npm ci
npm run build
npm run analyze
```

Open `build/bundle-report.html` to inspect the source-map treemap. Reports and
source maps live under the ignored `build/` directory. The analyzer requires
production source maps, which Create React App generates by default.

## Initial audit

The original entry JavaScript was 149,823 bytes, or 48,310 bytes using Node's
default `zlib.gzipSync`. Removing repeated API endpoint strings reduced it to
149,741 bytes, or 48,297 bytes gzipped, in the local production build. Both
measurements are well below 200 KB gzipped. The change saves 13 compressed
bytes, so it should not be expected to noticeably change page load time.

The source-map report identified React DOM as the largest mapped module
(129,475 uncompressed bytes in the measured build). A trial split of the result
view increased initial JavaScript size because of the chunk loader, so that
split was dropped. Recheck the report after dependency or feature changes
before introducing additional chunks.
