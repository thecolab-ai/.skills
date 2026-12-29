#!/usr/bin/env python3
"""Read Australian Classification film and game feeds or one exact title record."""
import argparse
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit
import unicodedata
import html
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.classification.gov.au/"
TITLES = ROOT + "titles/"
OWNER = "Australian Classification"
FEEDS = {"films": ("F", "Films"), "games": ("C", "Computer Games")}
SCOPE = ("Limited RSS snapshot. Excludes Refused Classification and X 18+. Dates are feed publication "
         "times. Title links can be unavailable. Newer or other versions may exist.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)

    def resource(address):
        parts = urlsplit(address)
        params = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True, errors="strict")
        return parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"), sorted(params)

    if not final or resource(final) != resource(url):
        raise ValueError("Redirect changed the source path or query")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def title_key(text):
    # NFKD would expand the trade mark to literal "TM" within the title.
    value = plain(re.sub("[™®]", "", text))
    return re.sub(r"\bfavourite(s?)\b", r"favorite\1", value)


def required(value):
    if not value or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or damaged text")
    return value.strip()


def slug_ok(slug):
    return re.fullmatch(r"[a-z0-9][a-z0-9_-]*", slug)


def record(page, slug):
    page = visible_html(page)
    canonical = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if (len(canonical) != 1 or canonical[0].removesuffix("/") not in (f"/titles/{slug}", TITLES + slug)
            or "</html>" not in page):
        raise ValueError("Wrong or incomplete title page")
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)

    def field(name):
        value, = re.findall(r'views-label-field-' + name + r'">[^<]+</span><div class="field-content">(.*?)</div>',
                            page, re.S)
        return required(unescape(re.sub(r"<[^>]*>", "", value)))

    day = datetime.strptime(field("date"), "%d %B %Y").date()
    if day > datetime.now(timezone(timedelta(hours=11))).date():
        raise ValueError("Future classification date")
    extras = {}
    for label, value in re.findall(r'views-label-field-[a-z0-9-]+">([^<]+)</span><div class="field-content">(.*?)</div>',
                                   page, re.S):
        key = {"Year of production": "year", "Duration": "duration", "Version": "version",
               "Developer": "developer", "Director/Creator": "director_creator", "Publisher": "publisher",
               "Producer": "producer", "Country of origin": "country", "Language": "language",
               "Alternative titles": "alternative_titles"}.get(label)
        if key and value.strip():
            extras[key] = unescape(re.sub(r"<[^>]*>", "", value)).strip()
    notes = re.findall(r'views-label-field-[a-z0-9-]+-web[a-z]+">([^<]+)</strong><div class="field-content">(.*?)</div>',
                       page, re.S)
    if notes:
        extras["content_notes"] = [{"topic": unescape(label), "text": unescape(re.sub(r"<[^>]*>", " ", value)).strip()}
                                   for label, value in notes]
    return dict(title=required(unescape(re.sub(r"<[^>]*>", "", title))), slug=slug, url=TITLES + slug,
                classification_date=day.isoformat(), classification=field("key"),
                classification_number=field("classification-number"), consumer_advice=field("consumer-advice"),
                category=field("category"), category_detail=field("category-detail"), media_type=field("media-type"),
                **extras)


def feed(text, kind):
    xml = ET.fromstring(text)
    channel, = xml.findall("channel")
    expected = "Latest classification decisions - " + FEEDS[kind][1]
    if (xml.tag != "rss" or channel.findtext("title") != expected or channel.findtext("link") != ROOT
            or any(node.get("rel") == "next" for node in xml.iter())):
        raise ValueError("Unexpected or paged feed")
    entries = channel.findall("item")
    if not entries:
        if (xml.get("version") != "2.0" or list(xml) != [channel]
                or [node.tag for node in channel] != ["title", "link", "description", "language"]
                or channel.findtext("description", "").strip() or channel.findtext("language") != "en"
                or any(list(node) for node in channel)
                or any((node.tail or "").strip() for node in xml.iter())
                or (channel.text or "").strip() or (xml.text or "").strip()):
            raise ValueError("Unverified empty decision feed")
    if len(entries) != len(xml.findall(".//item")):
        raise ValueError("Missing or incomplete list of decisions")
    candidates, skipped, seen, conflicts = [], [], {}, set()
    for pos, item in enumerate(entries, 1):
        try:
            row = decision(item, kind)
        except (ValueError, TypeError, OverflowError) as exc:
            skipped.append(dict(position=pos, title=item.findtext("title") or None, reason=str(exc)))
            continue
        slug = row["slug"]
        if slug in seen and seen[slug] != row:
            conflicts.add(slug)
        seen[slug] = row
        candidates.append((pos, row))
    rows, included = [], set()
    for pos, row in candidates:
        slug = row["slug"]
        if slug in conflicts or slug in included:
            reason = "Conflicting decisions" if slug in conflicts else "Repeated decision"
            skipped.append(dict(position=pos, title=row["title"], reason=reason))
        else:
            included.add(slug)
            rows.append(row)
    return rows, sorted(skipped, key=lambda x: x["position"])


def decision(item, kind):
    for key in ("link", "title", "pubDate", "description"):
        if len(item.findall(key)) != 1:
            raise ValueError(f"Missing or repeated {key}")
    url = required(item.findtext("link"))
    slug = url.removeprefix(TITLES)
    if not url.startswith(TITLES) or not slug_ok(slug):
        raise ValueError("Unexpected title URL")
    published = parsedate_to_datetime(required(item.findtext("pubDate")))
    if published.tzinfo is None or published > datetime.now(timezone.utc):
        raise ValueError("Invalid publication time")
    description = required(item.findtext("description"))
    fields = re.fullmatch(r"Category: (.+?), Media type: (.+?), Classification: (.+?), "
                r"Consumer advice: (.+?), (?:Author|Director/Creator): .*", description, re.S)
    if not fields:
        raise ValueError("Missing classification or advice")
    detail, media, rating, advice = map(required, fields.groups())
    credits = {}
    for label, value in re.findall(r", (Author|Publisher|Director/Creator|Producer|Year): (.*?)"
                                   r"(?=, (?:Publisher|Producer|Year): |$)", description, re.S):
        if value.strip():
            credits[label.lower().replace("/", "_")] = value.strip()
    return dict(title=required(item.findtext("title")), slug=slug, url=url, category=FEEDS[kind][1],
                category_detail=detail, media_type=media, classification=rating,
                consumer_advice=advice, published=published.astimezone(timezone.utc).isoformat(), **credits)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="kind", required=True)
    for name in (*FEEDS, "title"):
        command = sub.add_parser(name, allow_abbrev=False)
        command.add_argument("--json", action="store_true")
        if name == "title":
            command.add_argument("slug", help="exact URL name following /titles/")
        else:
            command.add_argument("--contains", help="case-insensitive substring in this feed only")
    url = ROOT + "rss-feeds"
    try:
        args = parser.parse_args(argv)
        if args.kind == "title":
            if not slug_ok(args.slug):
                raise Invalid("Supply the exact slug after /titles/")
            url = TITLES + args.slug
        else:
            if args.contains is not None and not plain(args.contains):
                raise Invalid("Supply part of a title")
            url = ROOT + "rss.xml?category=" + FEEDS[args.kind][0]
        text = fetch_text(url, allowed_hosts={"www.classification.gov.au"}, timeout=12, max_bytes=1000000)
        skipped = []
        if args.kind == "title":
            rows = matches = [record(text, args.slug)]
            latest = rows[0]["classification_date"]
            note = "One classification record only. Other editions and classifications may exist."
        else:
            rows, skipped = feed(text, args.kind)
            # Keep literal substring hits such as "favour" in "Favourites".
            query, alternate = plain(args.contains), title_key(args.contains or "")
            if query and not alternate:
                # A symbol-only search must not become an empty substring or "tm".
                matches = [r for r in rows if args.contains.strip() in r["title"]]
            else:
                matches = [r for r in rows if query in plain(r["title"]) or alternate in title_key(r["title"])]
            latest = max((r["published"] for r in rows), default=None)
            note = SCOPE
            if latest and datetime.now(timezone.utc) - datetime.fromisoformat(latest) > timedelta(days=7):
                note += " Latest feed entry is more than seven days old."
        meta = provenance(url, OWNER, latest_data=latest, licence="© Commonwealth of Australia. Check reuse terms.")
        meta.update(listed=len(rows) + len(skipped), returned=len(matches), total_matches=len(matches),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, partial_coverage=True, notice=note)
        if not rows and not skipped:
            meta["notice"] = "No decisions listed. Classification unknown. " + note
        if matches or not meta["listed"]:
            data = result_envelope(matches, meta)
        elif skipped:
            data = error_envelope(6, "No verified match in partial feed. Classification unknown.", meta)
        else:
            data = error_envelope(2, f"No match among {len(rows)} feed entries. Archive coverage unknown.", meta)
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if exc.status == 404 and args.kind == "title":
            data = error_envelope(2, "Title page unavailable (HTTP 404). Classification unknown.", provenance(url, OWNER))
        else:
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
            data = error_envelope(code, f"Source unavailable. {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError, ET.ParseError) as exc:
        data = error_envelope(6, f"Invalid classification data. {exc}", provenance(url, OWNER))
    meta = data["meta"]
    if meta.get("partial") and "--json" not in argv:
        print("Partial feed. Skipped", meta["skipped_count"], *meta["skipped"],
              file=sys.stderr if "error" in data else sys.stdout)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], url, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(f"{meta['returned']} of {meta['listed']} records. Latest {meta.get('latest_data') or 'unknown'}.", meta["notice"])
        for row in data["results"]:
            print(row["title"], row["classification"], row["consumer_advice"], sep=" | ")
            print("  ", row["category"], row["category_detail"], row["media_type"], sep=" | ")
            for key in ("year", "version", "duration", "developer", "author", "publisher", "director_creator",
                        "producer", "country", "language", "alternative_titles"):
                if key in row:
                    print("  ", key.replace("_", " ").capitalize(), row[key])
            for note in row.get("content_notes", []):
                print("  ", note["topic"], note["text"])
            if "published" in row:
                print("  Published", row["published"], row["url"])
            else:
                print("  Classified", row["classification_date"], row["classification_number"], row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
