#!/usr/bin/env python3
"""Check that the generated homepage Tailwind stylesheet is present and useful."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = ROOT / "tailwind.min.css"
HTML = ROOT / "index.html"

if not CSS.is_file():
    raise SystemExit("tailwind.min.css was not generated")

css = CSS.read_text(encoding="utf-8")
size = CSS.stat().st_size
if not 1 <= size < 100_000:
    raise SystemExit(f"Unexpected Tailwind CSS size: {size:,} bytes")

required = [
    ".hidden{",
    ".flex{",
    ".grid{",
    ".text-white",
    ".bg-zinc-900",
    ".md\\:col-span-4",
    ".sm\\:flex-row",
    ".hover\\:scale-105",
]
missing = [selector for selector in required if selector not in css]
if missing:
    raise SystemExit("Missing expected Tailwind selectors: " + ", ".join(missing))

html = HTML.read_text(encoding="utf-8")
if "cdn.tailwindcss.com" in html:
    raise SystemExit("The runtime Tailwind CDN must not be included")
if 'href="/tailwind.min.css?v=1"' not in html:
    raise SystemExit("Homepage must load the local compiled Tailwind stylesheet")

print(f"Validated local Tailwind CSS: {size:,} bytes; expected core selectors found.")
