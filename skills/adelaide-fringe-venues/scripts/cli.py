#!/usr/bin/env python3
"""Find Adelaide Fringe venue links and published venue accessibility notes."""
import unicodedata
import argparse
from datetime import datetime, timedelta
import gzip
import html
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "adelaidefringe.com.au"
STORAGE = "frg-assets-production.s3.ap-southeast-2.amazonaws.com"
ROOT = "https://" + HOST
INDEX = ROOT + "/sitemap.xml"
PREFIX = ROOT + "/fringetix/venues/"
SLUG = r"[a-z0-9][a-z0-9-]{0,220}"
ZONE = "Australia/Adelaide"
PUBLISHER = "Adelaide Fringe"
HEADINGS = {"Entrance", "Car parking", "Drop off point", "Box Office", "Toilet facilities", "Food and Drink"}
CAUTION = ("Venue only. Performance space access may differ. Check the specific space. "
           "Icons can disagree with the text. Keep the full wording. No inspection date or access guarantee.")


def age_warning(days):
    return " The newest matching venue entry is over 366 days old. Check for updates." if days > 366 else ""


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def search(raw, words, now, skipped=None):
    if skipped is None:
        skipped = []
    if raw.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            raw = stream.read(3000001)
    if len(raw) > 3000000 or b"<!DOCTYPE" in raw:
        raise ValueError("Unsupported sitemap")
    root = ET.fromstring(raw.decode("utf-8"))
    if not root.tag.endswith("}urlset"):
        raise ValueError("Expected a single sitemap")
    venues = {}
    for pos, entry in enumerate(root, 1):
        locs = entry.findall("{*}loc")
        url = (locs[0].text or "").strip() if len(locs) == 1 else ""
        if not entry.tag.endswith("}url") or not url:
            skipped.append(dict(entry=pos, url=url or f"{INDEX}#entry-{pos}", reason="Malformed sitemap entry"))
            continue
        if not url.startswith(PREFIX):
            continue
        slug = url[len(PREFIX):]
        try:
            stamp, = entry.findall("{*}lastmod")
            updated = datetime.fromisoformat((stamp.text or "").replace("Z", "+00:00"))
            if updated.tzinfo is None or updated > now:
                raise ValueError
        except ValueError:
            skipped.append(dict(entry=pos, url=url, reason="Invalid modification date"))
            continue
        if not re.fullmatch(SLUG, slug) or slug in venues:
            skipped.append(dict(entry=pos, url=url, reason="Invalid or duplicate venue slug"))
            continue
        venues[slug] = dict(slug=slug, url=url, modified=updated.isoformat())
    if not venues:
        raise ValueError("Venue index missing")
    rows = []
    for slug, row in venues.items():
        name = plain(slug)
        # Fringe splits some possessives into a separate "s" in the URL.
        joined = re.sub(r" s\b", "s", name)
        if all(word in name or word in joined for word in words):
            rows.append(row)
    if not rows:
        if skipped:
            raise ValueError("No verifiable match in partial sitemap")
        raise Invalid("No matching URL in Fringe sitemap. Venue coverage unknown.")
    latest = max(datetime.fromisoformat(v["modified"]) for v in rows)
    return rows, dict(indexed=len(venues), latest_data=latest.isoformat(), partial=bool(skipped),
                      warning="URL matches only. Page modification dates do not date the access information."
                      + age_warning((now - latest).days))


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def details(page, url, today, skipped=None):
    if skipped is None:
        skipped = []
    if ("</html>" not in page or "\ufffd" in page
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url]):
        raise ValueError("Incomplete or mismatched venue page")
    season, = re.findall(r"<title>[^<]+ \| Adelaide Fringe - (\d+ \w+ - \d+ \w+ \d{4})</title>", page)
    start, end = season.split(" - ")
    first = datetime.strptime(start + " " + end[-4:], "%d %B %Y").date()
    last = datetime.strptime(end, "%d %B %Y").date()
    if first > last or first > today + timedelta(days=366):
        raise ValueError("Expired or inconsistent festival dates")
    names = re.findall(r"""<h1 class=['"]heading-one['"]>([^<]+)</h1>""", page)
    addresses = re.findall(r"""<p class=['"]venue--header--address['"]>(.*?)</p>""", page, re.S)
    if len(names) != 1 or len(addresses) > 1:
        raise ValueError("Missing or ambiguous venue header")
    name = clean(names[0])
    address = clean(addresses[0]) or None if addresses else None
    section, = re.findall(r'<summary id="accessibility-accordion"[^>]*>\s*Venue accessibility information\s*'
                          r'</summary>(.*?)</details>', page, re.S)
    # Show listings have their own pagination outside the accessibility accordion.
    next_tag = re.compile(r"""<[^>]*\srel\s*=\s*['"]?next\b[^>]*>""", re.I)
    if next_tag.search(section) or any(
            not re.search(r"""href=['"]\?page=\d+#events['"]""", tag)
            for tag in next_tag.findall(page)):
        raise ValueError("Possibly paged venue access information")
    # Keep a malformed wrapper separate from the preceding good note.
    prefix, *blocks = re.split(r'(?=<div class="venue--accessible-item">|<div[^>]*>\s*<icon\b)', section)
    if re.search(r'<(?:icon|h3)\b|venue--accessible-item-content', prefix):
        blocks.insert(0, prefix)
    if not name or not blocks:
        raise ValueError("Changed venue access layout")
    item = re.compile(r'<div class="venue--accessible-item">\s*'
                      r'<icon aria-label="(Tick|Cross|Info)" data-icon="([^"]+)"[^>]*>.*?</icon>\s*'
                      r'<div class="venue--accessible-item-content compressed-basic">\s*'
                      r'<h3 class="type--body">([^<]+)</h3>(.*?)</div>\s*</div>', re.S)
    notes, photos, videos, descriptions = [], [], [], []
    rejected_headings = set()
    for pos, block in enumerate(blocks, 1):
        match = item.match(block)
        labels = re.findall(r'<h3[^>]*>(.*?)</h3>', block, re.S)
        title = (clean(labels[0]) if labels else "") or f"Item {pos}"
        if (not match or len(labels) != 1 or block.count("<icon") != 1
                or block.count("venue--accessible-item-content") != 1
                or match[2] != match[1].lower() or not clean(match[3])):
            skipped.append(dict(item=pos, heading=title, reason="Unverified accessibility item"))
            rejected_headings.update(clean(label) for label in labels)
            continue
        icon, content = match[1], match[4]
        text = clean(content)
        if icon == "Info" and not text and "<img " in content:
            photos.append(title)
            for alt in re.findall(r'<img\b[^>]*\salt="([^"]*)"', content):
                if clean(alt):
                    descriptions.append(dict(heading=title, text=clean(alt)))
        elif icon == "Info" and not text and title == "Access videos" and "</iframe>" in content:
            videos.append(title)
        elif not text or "<div" in content or title not in HEADINGS:
            skipped.append(dict(item=pos, heading=title, reason="Missing or unfamiliar note"))
            rejected_headings.add(title)
        else:
            notes.append((pos, dict(heading=title, icon=icon, text=text)))
    rows = []
    titles = [row["heading"] for _, row in notes]
    for pos, row in notes:
        if row["heading"] in rejected_headings or titles.count(row["heading"]) > 1:
            skipped.append(dict(item=pos, heading=row["heading"], reason="Duplicate note"))
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verified access notes")
    headings = {r["heading"] for r in rows}
    missing = sorted(HEADINGS - headings)
    unknown = missing + (["address"] if not address else [])
    warning = CAUTION
    if last < today:
        warning += " Festival dates have passed. Current programme unknown."
    if unknown:
        warning += " Partial listing. Unknown: " + ", ".join(unknown) + "."
    return rows, dict(venue=name, address=address, festival_dates=season, timezone=ZONE,
                      missing_headings=missing, partial=bool(unknown or skipped), photo_labels_omitted=photos,
                      photo_descriptions=descriptions,
                      video_labels_omitted=videos, warning=warning)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--search", help="words in a venue URL")
    mode.add_argument("--venue", help="exact venue slug")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    retry = None
    skipped = []
    opts = dict(allowed_hosts={HOST}, timeout=15, max_bytes=1500000)
    try:
        args = parser.parse_args(argv)
        now = datetime.now(ZoneInfo(ZONE))
        if args.venue is None:
            words = plain(args.search).replace(".", " ").replace("&", " ").split()
            if not words:
                raise Invalid("Supply URL keywords")
            raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST, STORAGE}, timeout=15, max_bytes=1500000)
            # The festival redirects to this object with a changing query string.
            if final != INDEX and final.partition("?")[0] != f"https://{STORAGE}/sitemap":
                raise ValueError("Unexpected Fringe sitemap redirect")
            rows, info = search(raw, words, now, skipped)
        else:
            if not re.fullmatch(SLUG, args.venue):
                raise Invalid("Use the exact slug from --search")
            url = PREFIX + args.venue
            raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **opts)
            if final.removesuffix("/") != url:
                raise ValueError("Unexpected venue redirect")
            rows, info = details(raw.decode("utf-8", "replace"), url, now.date(), skipped)
        meta = provenance(url, PUBLISHER, licence="© Adelaide Fringe. No open licence identified.")
        meta.update(info, returned=len(rows), paging_complete=True, skipped=skipped, skipped_count=len(skipped))
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} entries. See skipped for details."
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 2 if url != INDEX and exc.status == 404 else 5
        message, retry = str(exc), exc.retry_after
    except ZoneInfoNotFoundError:
        code, message = 3, "Adelaide timezone data required"
    except (ValueError, ET.ParseError, OSError, EOFError, zlib.error) as exc:
        code, message = 6, f"Could not verify Fringe venue data ({exc}). Check the source."
    meta = provenance(url, PUBLISHER)
    if skipped:
        meta.update(partial=True, skipped=skipped, skipped_count=len(skipped))
    return error_envelope(code, message, meta, retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" not in argv and meta.get("skipped"):
        print("Skipped", meta["skipped_count"], meta["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(meta["source_url"], data["error"]["message"], file=sys.stderr)
    else:
        print(PUBLISHER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(meta["warning"])
        if "venue" in meta:
            print(meta["venue"], meta["address"] or "Address unknown", meta["festival_dates"], ZONE, sep=" | ")
            print(meta["returned"], "notes | photos omitted", len(meta["photo_labels_omitted"]),
                  "| videos omitted", len(meta["video_labels_omitted"]))
            for row in data["results"]:
                print(row["heading"], row["icon"], row["text"], sep=" | ")
            for desc in meta["photo_descriptions"]:
                print(desc["heading"], "Photo description", desc["text"], sep=" | ")
        else:
            print(meta["returned"], "matches of", meta["indexed"], "venue URLs")
            for row in data["results"]:
                print(row["slug"], row["url"], "modified", row["modified"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
