#!/usr/bin/env python3
"""Create a smaller WebP site logo and update HTML references after page generation."""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "ReleasesTracker.com-Glossy-Media-Logo.png"
OUTPUT = ROOT / "ReleasesTracker.com-Glossy-Media-Logo.webp"
OLD_NAME = SOURCE.name
NEW_NAME = OUTPUT.name


def main():
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Original logo not found: {SOURCE}")

    with Image.open(SOURCE) as source:
        image = source.convert("RGBA")
        image.save(OUTPUT, format="WEBP", quality=90, method=6)

    original_bytes = SOURCE.stat().st_size
    optimized_bytes = OUTPUT.stat().st_size
    if optimized_bytes >= original_bytes:
        OUTPUT.unlink(missing_ok=True)
        raise RuntimeError(
            f"WebP logo is not smaller ({optimized_bytes} >= {original_bytes} bytes)"
        )

    updated_pages = 0
    for page in ROOT.rglob("*.html"):
        if ".git" in page.parts:
            continue
        content = page.read_text(encoding="utf-8")
        updated = content.replace(OLD_NAME, NEW_NAME)
        if updated != content:
            page.write_text(updated, encoding="utf-8")
            updated_pages += 1

    print(
        f"Optimized logo: {original_bytes:,} -> {optimized_bytes:,} bytes "
        f"({100 * (1 - optimized_bytes / original_bytes):.1f}% smaller); "
        f"updated {updated_pages} HTML pages."
    )


if __name__ == "__main__":
    main()
