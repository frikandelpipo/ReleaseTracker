#!/usr/bin/env python3
"""Generate static movie and TV detail pages from the permanent title archive."""
import html
import json
import re
import unicodedata
import shutil
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, urlparse

ROOT = Path(".")
MARKER = "<!-- RELEASESTRACKER_GENERATED_TITLE_PAGE -->"
TODAY = date.today()
WINDOW_END = TODAY + timedelta(days=180)
BASE = "https://releasestracker.com"
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
# Restore a small set of popular titles found as 404s in Google Search Console.
# These IDs have archived US/UK release records; the allowlist avoids opening
# the reality-TV and short-overview filters for every low-value title.
GSC_404_RECOVERY_TITLE_IDS = {
    "33238",   # Running Man
    "4656",    # Raw
    "249522",  # Beast Games
    "65282",   # Home Alone
    "8426",    # MTV Roadies
    "78648",   # Amazing Saturday
    "154770",  # Hello Saturday
    "91121",   # How Do You Play?
    "70672",   # Men on a Mission
    "80736",   # The Manager
    "1300926", # The Angry Birds Movie 3
}
# These popular GSC 404 titles exist in the live feed as TBA records. Keep
# their detail pages available without inventing a release date.
GSC_404_METADATA_ONLY_IDS = {"2912", "107113", "31991"}
ET.register_namespace("", SITEMAP_NS)

def slugify(value):
    value = unicodedata.normalize("NFKD", str(value or "").lower()).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value[:80].strip("-") or "title"

def esc(value):
    return html.escape(str(value or ""), quote=True)

def trim_words(value, limit):
    """Keep metadata within a character limit without cutting a word in half."""
    value = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(value) <= limit:
        return value
    shortened = value[:limit + 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return shortened + "…"

def metadata_for(title, overview):
    """Create concise, readable search metadata for each title page."""
    # Match high-impression Search Console queries with specific, accurate snippets.
    normalized_title = title.strip().casefold()
    if normalized_title == "the rookie":
        return (
            "The Rookie Release Date & Next Episode | ReleasesTracker",
            "The Rookie premiered on ABC on October 16, 2018. Check upcoming US and UK episode dates, the latest season schedule, and where to watch.",
        )
    if normalized_title == "emily in paris":
        return (
            "When Did Emily in Paris Come Out? Release Dates",
            "Emily in Paris first premiered on Netflix on October 2, 2020. See the latest US and UK season and episode release dates.",
        )
    if normalized_title == "rain catcher":
        return (
            "Rain Catcher Movie Release Date | ReleasesTracker",
            "Rain Catcher has a US digital/VOD release listed for December 18, 2026. Check the movie synopsis, release details and where to watch; no UK date is listed.",
        )

    title_candidate = f"{title} Release Date"
    if len(title_candidate) <= 60:
        seo_title = title_candidate
        if len(seo_title) + len(" | ReleasesTracker") <= 60:
            seo_title += " | ReleasesTracker"
    else:
        seo_title = trim_words(title_candidate, 60)

    description = f"Find {title} release dates in the US and UK."
    if overview:
        description += f" {overview}"
    else:
        description += " Find cinema, streaming, digital and physical release information."
    return seo_title, trim_words(description, 155)

def release_label(item):
    return {
        "CINEMA": "Cinema",
        "VOD": "Digital / VOD",
        "BLURAY": "Blu-ray",
        "TV": "TV episode / premiere",
    }.get(item.get("type"), "Release")

def provider_groups(item):
    groups = item.get("watch_providers") or {}
    labels = [
        ("Subscription", "flatrate"),
        ("Free", "free"),
        ("Rent", "rent"),
        ("Buy", "buy"),
    ]
    result = []
    for label, key in labels:
        names = list(dict.fromkeys(
            str(p.get("provider_name") or "").strip()
            for p in (groups.get(key) or [])
            if p.get("provider_name")
        ))
        if names:
            result.append((label, names))
    return result

def page_for(key, items, all_titles):
    media_type, tmdb_id = key.split(":", 1)
    primary = max(items, key=lambda x: (len((x.get("overview") or "")), float(x.get("popularity") or 0)))
    localized = (primary.get("localized") or {}).get("en") or {}
    title = str(localized.get("title") or primary.get("title") or "Untitled")
    overview = str(localized.get("overview") or primary.get("overview") or "").strip()
    genres = list(dict.fromkeys(
        g for item in items for g in ((item.get("localized") or {}).get("en") or {}).get("genres", item.get("genres") or [])
        if g
    ))
    poster = str(primary.get("poster") or "")
    poster = poster if poster.startswith("https://") else ""
    trailer_key = str(primary.get("trailer_key") or "")
    slug = slugify(title) + "-" + str(tmdb_id)
    route = f"/{media_type}/{slug}"
    canonical = BASE + route
    earliest = min((x.get("date") for x in items if x.get("date")), default="")
    all_dates = sorted(items, key=lambda x: (x.get("date") or "9999-99-99", x.get("type") or "", x.get("platform") or ""))
    unique = []
    seen = set()
    for item in all_dates:
        region = item.get("_region", "")
        signature = (region, item.get("date"), item.get("type"), item.get("platform"))
        if signature not in seen:
            seen.add(signature)
            unique.append(item)

    meta_date = earliest or "upcoming"
    seo_title, description = metadata_for(title, overview)
    media_label = "movie" if media_type == "movie" else "TV series"
    h1_text = f"{title} release dates"
    if title.strip().casefold() == "the rookie":
        h1_text = "The Rookie release date and next episode"
    elif title.strip().casefold() == "rain catcher":
        h1_text = "Rain Catcher movie release date"
    elif title.strip().casefold() == "emily in paris":
        h1_text = "When did Emily in Paris come out?"
    release_intro = (
        f"Browse announced and listed {media_label} release dates for {title} in the US and UK. "
        "Dates are grouped by region and release type when available."
    )
    if title.strip().casefold() == "emily in paris":
        release_intro = (
            "Emily in Paris first premiered on Netflix on October 2, 2020. "
            "The release records below separately show the latest listed US and UK season premiere information."
        )
    if title.strip().casefold() == "the rookie":
        release_intro = (
            "The Rookie first premiered on ABC on October 16, 2018. "
            "The entries below show the currently listed upcoming episode dates for the US and UK."
        )
    if title.strip().casefold() == "rain catcher":
        release_intro = (
            "Rain Catcher has a US digital/VOD release listed for December 18, 2026. "
            "No UK release date is currently listed."
        )

    # Add a page-specific overview using the release records shown below.
    region_counts = {
        region: sum(
            1 for item in items
            if item.get("_region") == region and item.get("date") and item.get("type") != "TBA"
        )
        for region in ("US", "UK")
    }
    dated_items = sorted(
        (item for item in items if item.get("date")),
        key=lambda item: (item.get("date"), item.get("_region", ""), item.get("type", "")),
    )
    upcoming_items = [item for item in dated_items if item.get("date") >= TODAY.isoformat()]
    next_release_text = ""
    if upcoming_items:
        next_item = upcoming_items[0]
        next_release_text = (
            f" The next upcoming date is {next_item.get('date')} "
            f"({next_item.get('_region', 'regional')} {release_label(next_item).lower()})."
        )
    elif dated_items:
        latest_item = dated_items[-1]
        next_release_text = (
            f" The most recent listed release date is {latest_item.get('date')} "
            f"({latest_item.get('_region', 'regional')} {release_label(latest_item).lower()})."
        )
    provider_names = sorted({
        str(provider.get("provider_name") or "").strip()
        for item in items
        for group in ("flatrate", "free", "rent", "buy")
        for provider in ((item.get("watch_providers") or {}).get(group) or [])
        if str(provider.get("provider_name") or "").strip()
    })
    provider_text = (
        " Last recorded viewing services include " + ", ".join(provider_names[:6]) + ". Check the release entries below for the date of each availability data snapshot."
        if provider_names else
        " Streaming and rental availability has not been listed in the current release data."
    )
    dated_entry_count = sum(1 for item in items if item.get("date") and item.get("type") != "TBA")
    if dated_entry_count:
        summary_text = (
            f"This page currently contains {dated_entry_count} confirmed release entries: "
            f"{region_counts['US']} for the US and {region_counts['UK']} for the UK."
            + next_release_text + provider_text
        )
    else:
        summary_text = (
            f"No confirmed US or UK release dates are currently listed for {title}. "
            "This page is kept available so release information can be added when dates are announced."
            + provider_text
        )
    if title.strip().casefold() == "emily in paris":
        summary_text = (
            "Emily in Paris first premiered on Netflix on October 2, 2020. "
            "The current release records list a further US and UK season premiere entry dated December 24, 2026; "
            "Netflix is listed in both regions. This later date is not the series' original premiere."
        )
    if title.strip().casefold() == "the rookie":
        if upcoming_items:
            next_date = upcoming_items[0].get("date")
            next_items = [item for item in upcoming_items if item.get("date") == next_date]
            next_regions = [region for region in ("US", "UK") if any(item.get("_region") == region for item in next_items)]
            next_platforms = list(dict.fromkeys(item.get("platform", "") for item in next_items if item.get("platform")))
            region_text = " and ".join(next_regions) if next_regions else "the listed regions"
            broadcaster_text = " and ".join(next_platforms) if next_platforms else "the listed broadcaster"
            summary_text = (
                "The Rookie first premiered on ABC on October 16, 2018. "
                f"The next listed episode date is {next_date} in the {region_text}, "
                f"with {broadcaster_text} listed as the broadcaster."
            )
        else:
            summary_text = (
                "The Rookie first premiered on ABC on October 16, 2018. "
                "No upcoming US or UK episode date is currently listed."
            )
    if title.strip().casefold() == "rain catcher":
        us_entries = [item for item in dated_items if item.get("_region") == "US"]
        uk_entries = [item for item in dated_items if item.get("_region") == "UK"]
        if us_entries:
            latest_us = max(us_entries, key=lambda item: item.get("date", ""))
            summary_text = (
                f"Rain Catcher has a US {release_label(latest_us).lower()} release listed for {latest_us.get('date')}. "
            )
        else:
            summary_text = "No confirmed US release date is currently listed for Rain Catcher. "
        summary_text += (
            "No UK release date is currently listed."
            if not uk_entries else
            f"A UK release date is listed for {min(item.get('date') for item in uk_entries)}."
        )
    summary_html = (
        '<section class="release-summary"><h2>Release schedule at a glance</h2>'
        f'<p>{esc(summary_text)}</p></section>'
    )

    schema_type = "Movie" if media_type == "movie" else "TVSeries"
    schema = {
        "@context": "https://schema.org",
        "@type": schema_type,
        "name": title,
        "description": overview,
        "url": canonical,
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
        "dateModified": TODAY.isoformat(),
        "inLanguage": "en",
    }
    if poster:
        schema["image"] = poster
    if genres:
        schema["genre"] = genres
    cinema_release_dates = [
        item.get("date") for item in items
        if media_type == "movie" and item.get("date") and item.get("type") == "CINEMA"
    ]
    if cinema_release_dates:
        schema["datePublished"] = min(cinema_release_dates)
    # Episode/season release dates are not necessarily the original TVSeries premiere.
    if media_type == "tv" and title.strip().casefold() == "emily in paris":
        # TVSeries datePublished describes the original series premiere, not
        # the latest season/episode date in the release feed.
        schema["datePublished"] = "2020-10-02"
    if media_type == "tv" and title.strip().casefold() == "the rookie":
        # Use the original series premiere, not the next scheduled episode.
        schema["datePublished"] = "2018-10-16"
    schema["sameAs"] = [
        f"https://www.themoviedb.org/{media_type}/{tmdb_id}"
    ]

    # Link to genuinely related, already-generated titles to strengthen crawl paths.
    current_genres = {str(g).lower() for g in genres}
    related = []
    for other_key, other_items in all_titles.items():
        if other_key == key:
            continue
        other_primary = max(other_items, key=lambda x: (len((x.get("overview") or "")), float(x.get("popularity") or 0)))
        other_localized = (other_primary.get("localized") or {}).get("en") or {}
        other_title = str(other_localized.get("title") or other_primary.get("title") or "Untitled")
        other_genres = {
            str(g).lower()
            for item in other_items
            for g in ((item.get("localized") or {}).get("en") or {}).get("genres", item.get("genres") or [])
            if g
        }
        overlap = len(current_genres.intersection(other_genres))
        if overlap < 1:
            continue
        other_media = other_key.split(":", 1)[0]
        other_id = other_key.split(":", 1)[1]
        other_route = f"/{other_media}/{slugify(other_title)}-{other_id}"
        popularity = max(float(x.get("popularity") or 0) for x in other_items)
        related.append((overlap, popularity, other_title, other_route))
    related.sort(key=lambda x: (x[0], x[1]), reverse=True)
    related_html = ""
    if related:
        related_html = '<section class="related"><h2>Related movies and series</h2><ul>' + "".join(
            f'<li><a href="{esc(route)}">{esc(name)}</a></li>'
            for _, _, name, route in related[:6]
        ) + '</ul></section>'

    # Give every generated detail page clear crawl paths to the main release guides.
    guide_links = [
        ("Upcoming movies", "/upcoming-movies"),
        ("Movies this month", "/movies-coming-out-this-month"),
        ("New movies this week", "/new-movies-this-week"),
        ("Movies in theaters this week", "/movies-in-theaters-this-week"),
        ("Movie release calendar", "/movie-release-calendar"),
        ("Where to watch", "/where-to-watch"),
        ("All movie release pages A–Z", "/movie-release-dates"),
    ] if media_type == "movie" else [
        ("Upcoming TV series", "/upcoming-tv-series"),
        ("Movie and TV release calendar", "/movie-release-calendar"),
        ("Where to watch", "/where-to-watch"),
        ("All TV series release pages A–Z", "/tv-series-release-dates"),
    ]
    guides_html = '<section class="related"><h2>Explore release guides</h2><ul>' + "".join(
        f'<li><a href="{esc(route)}">{esc(name)}</a></li>' for name, route in guide_links
    ) + '</ul></section>'

    rows = []
    for region in ("US", "UK"):
        regional = [x for x in unique if x.get("_region") == region and x.get("date") and x.get("type") != "TBA"]
        if not regional:
            continue
        rows.append(f'<section class="region"><h2>{region} release dates</h2><ul>')
        for item in regional:
            date_text = esc(item.get("date") or "Date TBA")
            label = esc(release_label(item))
            platform = esc(item.get("platform") or "")
            provider_html = ""
            groups = provider_groups(item)
            if groups:
                provider_html = (
                    f'<div class="providers"><strong>Availability data snapshot from: {esc(item.get("_archive_last_checked") or "date unknown")}</strong><br>'
                    + " · ".join(
                        f'<span><b>{esc(label)}</b>: {esc(", ".join(names[:4]))}</span>'
                        for label, names in groups
                    ) + "</div>"
                )
            platform_html = f'<span class="platform">{platform}</span>' if platform else ""
            rows.append(
                f'<li><time datetime="{date_text}">{date_text}</time>'
                f'<span class="kind">{label}</span>'
                f'{platform_html}{provider_html}</li>'
            )
        rows.append("</ul></section>")

    poster_html = f'<img class="poster" src="{esc(poster)}" alt="Poster for {esc(title)}" width="342" height="513" fetchpriority="high" decoding="async">' if poster else ""
    trailer_html = f'<p><a class="trailer" href="https://www.youtube.com/watch?v={quote(trailer_key)}" rel="nofollow">Watch the trailer</a></p>' if re.fullmatch(r"[A-Za-z0-9_-]{6,20}", trailer_key) else ""
    guide_route = "/upcoming-movies" if media_type == "movie" else "/upcoming-tv-series"
    guide_name = "Upcoming movies" if media_type == "movie" else "Upcoming TV series"
    breadcrumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": BASE + "/"},
            {"@type": "ListItem", "position": 2, "name": guide_name, "item": BASE + guide_route},
            {"@type": "ListItem", "position": 3, "name": title, "item": canonical},
        ],
    }
    og_image_html = '<meta property="og:image" content="' + esc(poster) + '">' if poster else ""
    twitter_image_html = '<meta name="twitter:image" content="' + esc(poster) + '">' if poster else ""
    genres_html = '<p class="genres">' + esc(" · ".join(genres)) + '</p>' if genres else ""
    rows_html = "".join(rows) if rows else "<p>Release dates have not yet been confirmed.</p>"
    schema_json = json.dumps(schema, ensure_ascii=False).replace("</", "<\\/")
    breadcrumb_json = json.dumps(breadcrumb, ensure_ascii=False).replace("</", "<\\/")
    return route, f"""<!doctype html>
<html lang="en">
<head>
{MARKER}
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(seo_title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">

  <link rel="icon" type="image/png" sizes="192x192" href="/android-chrome-192x192.png?v=4">
  <link rel="icon" type="image/png" sizes="48x48" href="/favicon-48x48.png?v=4">
  <link rel="icon" type="image/png" sizes="32x32" href="/favicon.png?v=4">
  <link rel="shortcut icon" href="/favicon.ico?v=4">
  <link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v=4">
  <link rel="manifest" href="/site.webmanifest">

<meta property="og:type" content="website">
<meta property="og:title" content="{esc(seo_title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(seo_title)}">
<meta name="twitter:description" content="{esc(description)}">
{og_image_html}
{twitter_image_html}

<script defer src="/analytics-consent.js"></script>
<link rel="preconnect" href="https://image.tmdb.org" crossorigin>
<script type="application/ld+json">{schema_json}</script>
<script type="application/ld+json">{breadcrumb_json}</script>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#09090b;color:#e4e4e7;font:16px/1.65 system-ui,-apple-system,Segoe UI,sans-serif}}main{{max-width:980px;margin:0 auto;padding:28px 20px 60px}}a{{color:#7dd3fc}}.crumb{{font-size:14px;color:#a1a1aa;margin-bottom:24px}}.crumb a{{color:#a1a1aa}}h1{{font-size:clamp(28px,5vw,44px);line-height:1.12;margin:0 0 12px}}h2{{font-size:22px;margin:28px 0 12px}}.intro{{color:#d4d4d8;max-width:760px}}.release-intro{{color:#d4d4d8;max-width:760px;margin:0 0 18px}}.release-summary{{border:1px solid #3f3f46;border-radius:12px;padding:4px 18px 14px;margin:18px 0;background:#111318}}.release-summary p{{color:#d4d4d8;margin:0}}.hero{{display:flex;gap:24px;align-items:flex-start;margin:22px 0 30px}}.poster{{width:190px;max-width:36%;height:auto;border-radius:12px;background:#27272a}}.details{{flex:1;min-width:0}}.genres{{color:#a1a1aa;font-size:14px}}.region{{border:1px solid #27272a;border-radius:12px;padding:4px 18px 14px;margin:16px 0;background:#18181b}}ul{{list-style:none;padding:0;margin:0}}li{{padding:14px 0;border-bottom:1px solid #27272a}}li:last-child{{border:0}}time{{font-weight:750;margin-right:10px}}.kind{{display:inline-block;background:#27272a;border-radius:5px;padding:2px 8px;font-size:12px;margin-right:8px}}.platform{{color:#a1a1aa;font-size:14px}}.providers{{font-size:13px;color:#a1a1aa;margin-top:5px}}.trailer{{display:inline-block;padding:8px 13px;border-radius:8px;background:#27272a;text-decoration:none}}.note{{color:#a1a1aa;font-size:13px;margin-top:26px}}.related{{border:1px solid #27272a;border-radius:12px;padding:4px 18px 14px;margin:20px 0;background:#18181b}}.related li{{padding:8px 0}}.back{{display:inline-block;margin-top:24px;text-decoration:none}}@media(max-width:600px){{.hero{{gap:14px}}.poster{{width:118px}}}}
</style>
</head>
<body><main>
<nav class="crumb" aria-label="Breadcrumb"><a href="/">Home</a> / <a href="{guide_route}">{esc(guide_name)}</a> / {esc(title)}</nav>
<h1>{esc(h1_text)}</h1>
<div class="hero">{poster_html}<div class="details"><p class="intro">{esc(overview)}</p>
{genres_html}
{trailer_html}</div></div>
<p class="release-intro">{esc(release_intro)}</p>
{summary_html}
<h2>{("Movie" if media_type == "movie" else "TV series")} release dates in the US and UK</h2>
{rows_html}
{guides_html}
{related_html}
<p class="note">Release dates and availability can change. ReleasesTracker combines currently listed release information for the US and UK. Streaming and store availability may vary by location. Data powered by <a href="https://www.themoviedb.org/" rel="nofollow">TMDB</a>; this product is not endorsed or certified by TMDB.</p>
<a class="back" href="{guide_route}">← Back to {esc(guide_name)}</a>
</main></body></html>
"""

def directory_page(media_type, grouped):
    """Build a crawlable A–Z index of generated title pages."""
    entries = []
    for key, items in grouped.items():
        if not key.startswith(media_type + ":"):
            continue
        primary = max(items, key=lambda x: (len((x.get("overview") or "")), float(x.get("popularity") or 0)))
        localized = (primary.get("localized") or {}).get("en") or {}
        title = str(localized.get("title") or primary.get("title") or "Untitled")
        tmdb_id = key.split(":", 1)[1]
        route = f"/{media_type}/{slugify(title)}-{tmdb_id}"
        dated = sorted((x for x in items if x.get("date") and x.get("type") != "TBA"), key=lambda x: x["date"])
        upcoming = [x for x in dated if x["date"] >= TODAY.isoformat()]
        display_date = upcoming[0] if upcoming else (dated[-1] if dated else None)
        date_text = ""
        if display_date:
            qualifier = "Next listed date" if upcoming else "Most recent listed date"
            date_text = f'<span class="date-note">{qualifier}: {esc(display_date["date"])} ({esc(display_date.get("_region") or "regional")})</span>'
        else:
            date_text = '<span class="date-note">Release date not confirmed</span>'
        entries.append((title, route, date_text))

    entries.sort(key=lambda item: item[0].casefold())
    label = "Movie" if media_type == "movie" else "TV series"
    plural = "movies" if media_type == "movie" else "TV series"
    route = "/movie-release-dates" if media_type == "movie" else "/tv-series-release-dates"
    heading = f"{label} release dates A–Z"
    description = (
        f"Browse {len(entries)} individual {plural} pages with available US and UK release information, "
        "including confirmed dates and availability details when announced."
    )
    groups = {}
    for entry in entries:
        letter = entry[0][0].upper() if entry[0] and entry[0][0].isalpha() else "#"
        groups.setdefault(letter, []).append(entry)

    sections = []
    for letter, group in sorted(groups.items()):
        list_items = "".join(
            f'<li><a href="{esc(item_route)}">{esc(title)}</a>{date_note}</li>'
            for title, item_route, date_note in group
        )
        sections.append(f'<section><h2 id="letter-{esc(letter.lower())}">{esc(letter)}</h2><ul>{list_items}</ul></section>')

    schema = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": heading,
        "description": description,
        "url": BASE + route,
        "mainEntity": {
            "@type": "ItemList",
            "numberOfItems": len(entries),
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": title, "url": BASE + item_route}
                for i, (title, item_route, _) in enumerate(entries)
            ],
        },
    }
    schema_json = json.dumps(schema, ensure_ascii=False).replace("</", "<\\/")
    style = (
        "body{margin:0;background:#09090b;color:#e4e4e7;font:16px/1.65 system-ui,-apple-system,Segoe UI,sans-serif}"
        "main{max-width:980px;margin:0 auto;padding:28px 20px 60px}a{color:#7dd3fc}"
        "h1{font-size:clamp(28px,5vw,44px);line-height:1.12}h2{font-size:22px;margin:24px 0 8px}"
        "p{color:#d4d4d8;max-width:760px}ul{list-style:none;padding:0;margin:0}"
        "li{padding:9px 0;border-bottom:1px solid #27272a}li a{font-weight:650}"
        ".date-note{display:block;color:#a1a1aa;font-size:13px}"
        ".letters{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 28px}"
        ".letters a{padding:3px 8px;border:1px solid #3f3f46;border-radius:6px;text-decoration:none}"
    )
    letters = "".join(
        f'<a href="#letter-{esc(letter.lower())}">{esc(letter)}</a>'
        for letter in sorted(groups)
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(heading)} | ReleasesTracker</title>
<meta name="description" content="{esc(trim_words(description, 155))}">
<link rel="canonical" href="{esc(BASE + route)}">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(heading)} | ReleasesTracker">
<meta property="og:description" content="{esc(trim_words(description, 155))}">
<meta property="og:url" content="{esc(BASE + route)}">
<script type="application/ld+json">{schema_json}</script>
<style>{style}</style>
</head>
<body><main>
<nav aria-label="Breadcrumb"><a href="/">Home</a> / {esc(heading)}</nav>
<h1>{esc(heading)}</h1>
<p>{esc(description)} Dates can change; an unannounced date is shown as unconfirmed rather than estimated.</p>
<nav class="letters" aria-label="Jump to letter">{letters}</nav>
{"".join(sections)}
<p><a href="{"/upcoming-movies" if media_type == "movie" else "/upcoming-tv-series"}">Back to {esc("upcoming movies" if media_type == "movie" else "upcoming TV series")}</a></p>
</main></body></html>"""


def add_directory_links(path, media_type):
    """Add a stable crawl path from the main guide to its full title index."""
    if not path.is_file():
        return
    marker = "<!-- RELEASESTRACKER_TITLE_DIRECTORY_LINKS -->"
    href = "/movie-release-dates" if media_type == "movie" else "/tv-series-release-dates"
    label = "Browse all movie release pages A–Z" if media_type == "movie" else "Browse all TV series release pages A–Z"
    block = (
        marker
        + f'<footer aria-label="Title archive" style="max-width:980px;margin:28px auto;padding:16px 20px;border-top:1px solid #3f3f46">'
        + f'<p><a href="{href}">{label}</a></p></footer>'
    )
    content = path.read_text(encoding="utf-8")
    content = re.sub(re.escape(marker) + r'.*?</footer>', "", content, flags=re.DOTALL)
    if "</body>" in content:
        content = content.replace("</body>", block + "</body>", 1)
    else:
        content += block
    path.write_text(content, encoding="utf-8")


def main():
    archive_path = ROOT / "title_archive.json"
    source_path = archive_path if archive_path.exists() else ROOT / "releases.json"
    data = json.loads(source_path.read_text(encoding="utf-8"))
    grouped = {}
    for region in ("US", "UK"):
        for raw in data.get(region, []):
            raw_date = raw.get("date") or ""
            title_id = str(raw.get("tmdb_id") or "")
            metadata_only = raw.get("type") == "TBA" and title_id in GSC_404_METADATA_ONLY_IDS
            try:
                release_date = date.fromisoformat(raw_date) if raw_date else None
            except ValueError:
                continue
            if release_date and release_date > WINDOW_END:
                continue
            if raw.get("type") == "TBA" and not metadata_only:
                continue
            if raw.get("media_type") not in ("movie", "tv"):
                continue
            recover_gsc_404 = title_id in GSC_404_RECOVERY_TITLE_IDS
            if not title_id or not raw.get("poster"):
                continue
            if len((raw.get("overview") or "").strip()) < 100 and not (recover_gsc_404 or metadata_only):
                continue
            popularity = float(raw.get("popularity") or 0)
            if popularity < 1:
                continue
            genres = {str(g).lower() for g in (raw.get("genres") or [])}
            if raw.get("media_type") == "tv" and genres.intersection({"reality", "talk", "news"}) and not (recover_gsc_404 or metadata_only):
                continue
            item = dict(raw)
            item["_region"] = region
            key = f'{raw["media_type"]}:{raw["tmdb_id"]}'
            grouped.setdefault(key, []).append(item)

    generated = set()
    urls = []
    changed_urls = set()
    for key, items in grouped.items():
        route, content = page_for(key, items, grouped)
        path = ROOT / (route.lstrip("/") + ".html")
        path.parent.mkdir(parents=True, exist_ok=True)
        # Avoid rewriting identical pages every day just because dateModified is
        # generated from TODAY. Preserve the existing dateModified when the actual
        # page content has not changed; this also keeps sitemap lastmod truthful.
        content_changed = True
        if path.exists():
            previous_content = path.read_text(encoding="utf-8")
            normalize_modified = lambda value: re.sub(
                r'("dateModified"\s*:\s*")[^"]+(")',
                r'\1__DATE_MODIFIED__\2',
                value,
            )
            content_changed = normalize_modified(previous_content) != normalize_modified(content)
            if not content_changed:
                content = previous_content
        if content_changed:
            path.write_text(content, encoding="utf-8")
            changed_urls.add(BASE + route)
        generated.add(path.resolve())
        urls.append(BASE + route)

    # Re-adopt older generated detail pages that are still present in the
    # repository but were previously dropped from the manifest or sitemap.
    for media_dir in (ROOT / "movie", ROOT / "tv"):
        if not media_dir.is_dir():
            continue
        for old_path in media_dir.glob("*.html"):
            old_content = old_path.read_text(encoding="utf-8")
            if MARKER not in old_content:
                continue
            canonical_match = re.search(r'<link rel="canonical" href="([^"]+)"', old_content)
            if canonical_match and canonical_match.group(1).startswith(BASE + "/"):
                if canonical_match.group(1) not in urls:
                    urls.append(canonical_match.group(1))

    # Create permanent, crawlable A–Z indexes so every generated title page
    # has a direct internal link from a main guide, not only from the sitemap.
    movie_index = ROOT / "movie-release-dates.html"
    tv_index = ROOT / "tv-series-release-dates.html"
    movie_index.write_text(directory_page("movie", grouped), encoding="utf-8")
    tv_index.write_text(directory_page("tv", grouped), encoding="utf-8")
    urls.extend([BASE + "/movie-release-dates", BASE + "/tv-series-release-dates"])
    add_directory_links(ROOT / "upcoming-movies.html", "movie")
    add_directory_links(ROOT / "upcoming-tv-series.html", "tv")
    add_directory_links(ROOT / "movie-release-calendar.html", "movie")

    manifest_path = ROOT / ".generated-title-pages.txt"
    if manifest_path.exists():
        for line in manifest_path.read_text(encoding="utf-8").splitlines():
            old_path = ROOT / line.strip()
            if old_path.is_file() and MARKER in old_path.read_text(encoding="utf-8"):
                generated.add(old_path.resolve())
    manifest_path.write_text(
        "\n".join(sorted(str(path.relative_to(Path.cwd())) for path in generated)) + "\n",
        encoding="utf-8",
    )

    sitemap_path = ROOT / "sitemap.xml"
    tree = ET.parse(sitemap_path)
    root = tree.getroot()
    # Keep the sitemap aligned with the pages generated from the current
    # release dataset. Old movie/TV URLs otherwise accumulate indefinitely
    # when a title no longer has eligible release records.
    current_title_urls = set(urls)
    existing_nodes = {}
    for node in list(root.findall(f"{{{SITEMAP_NS}}}url")):
        loc_node = node.find(f"{{{SITEMAP_NS}}}loc")
        if loc_node is None or not loc_node.text:
            continue
        existing_url = loc_node.text
        parsed = urlparse(existing_url)
        if parsed.path.startswith(("/movie/", "/tv/")) and existing_url not in current_title_urls:
            old_page = ROOT / (parsed.path.lstrip("/") + ".html")
            if not old_page.is_file() or MARKER not in old_page.read_text(encoding="utf-8"):
                root.remove(node)
                continue
        existing_nodes[existing_url] = node
    for url in sorted(urls):
        if url in existing_nodes:
            if url in changed_urls:
                lastmod = existing_nodes[url].find(f"{{{SITEMAP_NS}}}lastmod")
                if lastmod is None:
                    lastmod = ET.SubElement(existing_nodes[url], f"{{{SITEMAP_NS}}}lastmod")
                lastmod.text = TODAY.isoformat()
            continue
        node = ET.SubElement(root, f"{{{SITEMAP_NS}}}url")
        ET.SubElement(node, f"{{{SITEMAP_NS}}}loc").text = url
        ET.SubElement(node, f"{{{SITEMAP_NS}}}lastmod").text = TODAY.isoformat()

    ET.indent(tree, space="  ")
    tree.write(sitemap_path, encoding="utf-8", xml_declaration=True)

    print(f"Generated {len(generated)} title pages (movies and TV series); sitemap now contains {len(root)} URLs.")

if __name__ == "__main__":
    main()
