#!/usr/bin/env python3
"""Create responsive WebP logo variants and update generated/static HTML references."""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "ReleasesTracker.com-Glossy-Media-Logo.png"
OUTPUT = ROOT / "ReleasesTracker.com-Glossy-Media-Logo.webp"
VARIANTS = {
    560: ROOT / "ReleasesTracker.com-Glossy-Media-Logo-560.webp",
    380: ROOT / "ReleasesTracker.com-Glossy-Media-Logo-380.webp",
}
OLD_NAME = SOURCE.name
NEW_NAME = OUTPUT.name


def save_webp(image, path):
    image.save(path, format="WEBP", quality=88, method=6)
    if path.stat().st_size >= SOURCE.stat().st_size:
        path.unlink(missing_ok=True)
        raise RuntimeError(f"WebP asset is not smaller than original: {path.name}")


def main():
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Original logo not found: {SOURCE}")

    with Image.open(SOURCE) as source:
        image = source.convert("RGBA")
        save_webp(image, OUTPUT)
        original_width, original_height = image.size
        for width, path in VARIANTS.items():
            height = round(original_height * width / original_width)
            resized = image.resize((width, height), Image.Resampling.LANCZOS)
            save_webp(resized, path)

    updated_pages = 0
    for page in ROOT.rglob("*.html"):
        if ".git" in page.parts:
            continue
        content = page.read_text(encoding="utf-8")
        updated = content.replace(OLD_NAME, NEW_NAME)
        if updated != content:
            page.write_text(updated, encoding="utf-8")
            updated_pages += 1

    sizes = {path.name: path.stat().st_size for path in [OUTPUT, *VARIANTS.values()]}
    print(
        f"Original PNG: {SOURCE.stat().st_size:,} bytes; "
        f"responsive WebP variants: {sizes}; updated {updated_pages} HTML pages."
    )


if __name__ == "__main__":
    main()
