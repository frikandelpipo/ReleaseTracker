#!/usr/bin/env python3
"""Build standard browser, iOS and Android icon sizes from the repository favicon.png."""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "favicon.png"

def main():
    with Image.open(SOURCE) as source:
        image = source.convert("RGBA")
        if image.width != image.height:
            raise ValueError(f"favicon.png must be square, got {image.size}")
        for size, filename in (
            (48, "favicon-48x48.png"),
            (180, "apple-touch-icon.png"),
            (192, "android-chrome-192x192.png"),
            (512, "android-chrome-512x512.png"),
        ):
            image.resize((size, size), Image.Resampling.LANCZOS).save(
                ROOT / filename, format="PNG", optimize=True
            )
        image.save(ROOT / "favicon.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])
    print("Generated browser, Apple and Android icons from favicon.png")

if __name__ == "__main__":
    main()
