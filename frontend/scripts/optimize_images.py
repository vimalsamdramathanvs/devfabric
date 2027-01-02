"""Generate responsive WebP and PNG/JPEG fallbacks from local source images."""

import argparse
from pathlib import Path

from PIL import Image, ImageOps


def optimize(source: Path, output: Path, widths: list[int]) -> list[tuple[Path, Path]]:
    """Optimize supported images without upscaling or copying metadata."""
    if source.resolve() == output.resolve():
        raise ValueError("Source and output directories must be different")
    if not widths or any(width <= 0 for width in widths):
        raise ValueError("Widths must be positive integers")
    paths = [
        path for path in sorted(source.iterdir())
        if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg"}
    ]
    if len({path.stem.casefold() for path in paths}) != len(paths):
        raise ValueError("Source images must have unique filenames without extensions")
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for path in paths:
        with Image.open(path) as original:
            image = ImageOps.exif_transpose(original)
            has_alpha = image.mode in ("RGBA", "LA") or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
            for width in sorted({min(width, image.width) for width in widths}):
                height = max(1, round(image.height * width / image.width))
                resized = image.resize((width, height), Image.Resampling.LANCZOS)
                stem = f"{path.stem}-{width}"
                webp = output / f"{stem}.webp"
                fallback = output / f"{stem}.{'png' if has_alpha else 'jpg'}"
                resized.save(webp, "WEBP", quality=85, method=6)
                if has_alpha:
                    resized.save(fallback, "PNG", optimize=True)
                else:
                    resized.save(fallback, "JPEG", quality=85, optimize=True, progressive=True)
                results.append((webp, fallback))
    return results


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=root / "assets")
    parser.add_argument("--output", type=Path, default=root / "public" / "images")
    parser.add_argument("--width", type=int, action="append", dest="widths")
    args = parser.parse_args()
    for webp, fallback in optimize(args.source, args.output, args.widths or [96, 192]):
        print(f"{webp.name}: {webp.stat().st_size} bytes; {fallback.name}: {fallback.stat().st_size} bytes")


if __name__ == "__main__":
    main()
