import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts.optimize_images import optimize


class OptimizeImagesTests(unittest.TestCase):
    def test_transparent_image_gets_webp_and_png_without_upscaling(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            Image.new("RGBA", (100, 50), (50, 100, 150, 128)).save(source / "mark.png")
            outputs = optimize(source, root / "output", [50, 200])
            self.assertEqual(len(outputs), 2)
            for webp, fallback in outputs:
                self.assertEqual(fallback.suffix, ".png")
                with Image.open(webp) as image, Image.open(fallback) as png:
                    self.assertEqual(image.size, png.size)
                    self.assertLessEqual(image.width, 100)
                    self.assertEqual(png.mode, "RGBA")

    def test_opaque_image_gets_jpeg_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            Image.new("RGB", (40, 20), "blue").save(source / "photo.jpg")
            [(webp, fallback)] = optimize(source, root / "output", [20])
            self.assertEqual(webp.suffix, ".webp")
            self.assertEqual(fallback.suffix, ".jpg")
            with Image.open(fallback) as image:
                self.assertEqual(image.size, (20, 10))

    def test_rejects_invalid_output_and_widths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(ValueError):
                optimize(root, root, [10])
            with self.assertRaises(ValueError):
                optimize(root, root / "output", [0])
