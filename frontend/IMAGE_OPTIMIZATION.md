# Image optimization

The DevFabric mark uses WebP with a PNG fallback through a `picture` element.
The original artwork lives in `assets/devfabric-mark.png`. Generated files
are committed under `public/images/` so the frontend build needs no image tools.

The generated mark sizes are 2,018 bytes WebP versus 7,379 bytes PNG at 96px,
and 4,110 bytes WebP versus 13,705 bytes PNG at 192px.

From `frontend/`, install the optional tooling and regenerate the assets.

```sh
python -m pip install -r requirements-images.txt
npm run images:optimize
```

The script accepts `--source`, `--output`, and repeatable `--width` arguments.
It handles PNG and JPEG sources, respects EXIF orientation, avoids upscaling,
and writes WebP plus PNG for transparent images or JPEG for opaque images.
Source filenames must have unique stems. The default widths are 96 and 192
pixels. For other sizes, for example, run

```sh
python scripts/optimize_images.py --source assets --output public/images --width 320 --width 640
```

Use `picture` with a WebP source, a fallback `img`, intrinsic dimensions,
and appropriate alternative text. Decorative images next to equivalent text
can use an empty `alt`. Check the printed file sizes and visually review new
assets before committing them. The source artwork stays outside the public
build.

Run the pipeline tests after installing Pillow.

```sh
python -m unittest discover -s tests
```
