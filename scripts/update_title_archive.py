#!/usr/bin/env python3
"""Keep a durable, date-stamped archive of movie and TV release records."""
import json
from datetime import date
from pathlib import Path

ROOT = Path(".")
SOURCE = ROOT / "releases.json"
ARCHIVE = ROOT / "title_archive.json"
REGIONS = ("US", "UK")
# Preserve metadata-only records for high-value titles surfaced as GSC 404s.
GSC_404_METADATA_ONLY_IDS = {"2912", "107113", "31991"}


def record_key(item):
    return (
        str(item.get("media_type") or ""),
        str(item.get("tmdb_id") or ""),
        str(item.get("date") or ""),
        str(item.get("type") or ""),
        str(item.get("platform") or ""),
    )


def main():
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    archive = json.loads(ARCHIVE.read_text(encoding="utf-8")) if ARCHIVE.exists() else {}
    checked = date.today().isoformat()
    added = updated = 0

    for region in REGIONS:
        records = {}
        for old in archive.get(region, []):
            if old.get("media_type") in ("movie", "tv") and old.get("tmdb_id"):
                records[record_key(old)] = old

        for current in source.get(region, []):
            if current.get("media_type") not in ("movie", "tv") or not current.get("tmdb_id"):
                continue
            if current.get("type") == "TBA" and str(current.get("tmdb_id")) not in GSC_404_METADATA_ONLY_IDS:
                continue
            item = dict(current)
            key = record_key(item)
            previous = records.get(key)
            if previous:
                previous_content = {k: v for k, v in previous.items() if k != "_archive_last_checked"}
                item["_archive_last_checked"] = (
                    previous.get("_archive_last_checked", checked)
                    if previous_content == item else checked
                )
                updated += 1
            else:
                item["_archive_last_checked"] = checked
                added += 1
            records[key] = item

        archive[region] = sorted(
            records.values(),
            key=lambda item: (
                str(item.get("date") or "9999-99-99"),
                str(item.get("media_type") or ""),
                str(item.get("title") or ""),
                str(item.get("tmdb_id") or ""),
            ),
        )

    ARCHIVE.write_text(
        json.dumps(archive, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    total = sum(len(archive.get(region, [])) for region in REGIONS)
    print(f"Permanent title archive: {total} regional release records ({added} new, {updated} refreshed).")


if __name__ == "__main__":
    main()
