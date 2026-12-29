#!/usr/bin/env python3
"""Read DFAT Smartraveller updates and regional qualifications for Australians."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

# HTML rel is a space-separated list of case-insensitive tokens.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s/>]))""", re.I)
HOST = "www.smartraveller.gov.au"
ROOT = "https://" + HOST
DIRECTORY = ROOT + "/destinations"
URL = DIRECTORY + "-export"
PLACEHOLDER = DIRECTORY + "/no-travel-advice"
OWNER = "Department of Foreign Affairs and Trade's Smartraveller website - www.smartraveller.gov.au"
LICENCE = "Creative Commons Attribution with exceptions and separate terms for digital material."
NOTE = ("For Australians. Overall advice may differ by area. Check the linked destination page for "
        "current advice and full regional warnings. Directory Updated is distinct from the API change "
        "timestamp, whose time zone is unspecified. Advice older than 90 days is flagged.")
LEVELS = ("Exercise normal safety precautions", "Exercise a high degree of caution",
          "Reconsider your need to travel", "Do not travel")
# Match common abbreviations only to a whole verified title. For instance,
# an ordinary substring search for NZ would return Tanzania.
ALIASES = {"nz": "New Zealand", "uk": "United Kingdom", "us": "United States of America",
           "usa": "United States of America", "uae": "United Arab Emirates",
           "png": "Papua New Guinea", "turkey": "Türkiye"}


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page or parameters")
    return body.decode("utf-8", "replace")


def fetch_json(url, **options):
    return json.loads(fetch_text(url, accept="application/json,*/*", expect_json=True, **options))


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


def clean(raw):
    if not isinstance(raw, str) or "\ufffd" in raw or "<" in raw:
        raise ValueError("Invalid text")
    value = " ".join(html.unescape(html.unescape(raw)).replace("&**", "'").split())
    if not value:
        raise ValueError("Missing wording")
    return value


def directory(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or NEXT_LINK.search(page) or re.search("pager__item--next", page, re.I):
        raise ValueError("Incomplete destination directory")
    head, body = re.findall(r'<table class="views-table views-view-table cols-4">\s*<thead>(.*?)</thead>\s*'
                            r'<tbody>(.*?)</tbody>\s*</table>', page, re.S)[0]
    if page.count("<tbody>") != 1 or clean(re.sub("<[^>]+>", " ", head)) != "Destination Region Overall Advice Level Updated":
        raise ValueError("Changed destination table")
    rows = re.findall(r"(<tr\b[^>]*>.*?</tr>)", body, re.S)
    if len(rows) != body.count("<tr") or (not rows and body.strip()):
        raise ValueError("Missing directory rows")
    links = {}
    skipped = []
    for pos, row in enumerate(rows, 1):
        try:
            if (not row.startswith("<tr>") or re.search(r"<(?:del|s|strike)\b|\bhidden\b|display\s*:\s*none|d-none", row, re.I)):
                raise ValueError("Changed or hidden row")
            cells = re.findall("<td\\b[^>]*>(.*?)</td>", row, re.S)
            name, region, level, stamp = cells
            path, = re.findall(r'href="(/destinations/[a-z/-]+)"', name)
            url = ROOT + path
            if url == PLACEHOLDER:
                continue
            fields = tuple(clean(re.sub("<[^>]+>", " ", t)) for t in cells)
            links.setdefault(url, []).append(fields)
        except ValueError:
            first = re.search(r"<td\b[^>]*>(.*?)</td>", row, re.S)
            label = html.unescape(re.sub("<[^>]+>", "", first[1])).strip() if first else None
            skipped.append(dict(directory_row=pos, destination=label, reason="Unverified directory row"))
    return links, skipped


def record(d, fields, today):
    title, region, level, stamp = fields
    if (level not in LEVELS or [clean(d[key]) for key in ("title", "field_region", "field_overall_advice_level")]
            != [title, region, level] or not d["field_url"].startswith(DIRECTORY + "/" + region.lower().replace(" ", "-") + "/")):
        raise ValueError("Destination, region or level differs between sources")
    updated = datetime.strptime(stamp, "%d %b %Y").date()
    changed = datetime.strptime(d["changed"], "%a, %Y-%m-%d %H:%M")
    if changed.strftime("%a, %Y-%m-%d %H:%M") != d["changed"] or not updated <= changed.date() <= today:
        raise ValueError("Inconsistent dates")
    summary = clean(d["field_last_update_notes"])
    details = clean(d["field_advice_levels"])
    if level.lower() not in summary.lower() or level.lower() not in details.lower():
        raise ValueError("Inconsistent overall advice")
    if "higher" in summary.lower() and not any(l.lower() in details.lower() for l in LEVELS[LEVELS.index(level)+1:]):
        raise ValueError("Missing higher regional level")
    return dict(destination=title, region=region, overall=level, updated=updated.isoformat(),
                api_changed=d["changed"], older_than_90_days=(today-updated).days > 90,
                latest_update=clean(d["field_last_update"]), advice=summary, advice_levels=details, url=d["field_url"])


def parse(doc, page, today):
    page = visible_html(page)
    if not isinstance(doc, list):
        raise ValueError("No destination feed")
    links, skipped = directory(page)
    counts = Counter(d.get("field_url") for d in doc if isinstance(d, dict) and isinstance(d.get("field_url"), str))
    rows = []
    for pos, d in enumerate(doc, 1):
        try:
            url = d["field_url"]
            if url == PLACEHOLDER and d["title"] == "No travel advice":
                continue
            if counts[url] != 1 or len(links.get(url, [])) != 1:
                raise ValueError("Missing or repeated destination link")
            rows.append(record(d, links[url][0], today))
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append(dict(feed_row=pos, destination=d.get("title") if isinstance(d, dict) else None, reason=str(exc)))
    for url in links.keys() - counts.keys():
        skipped.append(dict(destination=links[url][0][0], reason="Directory destination missing from feed"))
    if not rows:
        raise ValueError("No verifiable destinations")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("destination", help="Part of the published destination name")
    parser.add_argument("--substring", action="store_true", help="Search within names without expanding aliases")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = plain(args.destination)
        if not term:
            raise Invalid("Supply a destination name")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        doc = fetch_json(URL, allowed_hosts=[HOST], timeout=20, max_bytes=1_500_000)
        page = fetch_text(DIRECTORY, allowed_hosts=[HOST], timeout=20, max_bytes=1_500_000)
        rows, skipped = parse(doc, page, today)
        alias = None if args.substring else ALIASES.get(re.sub(r"\.\s*", "", term))
        if alias:
            results = [r for r in rows if plain(alias) == plain(r["destination"])]
        else:
            results = [r for r in rows if term in plain(r["destination"])]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=max((r["updated"] for r in results), default=None))
        meta.update(directory=DIRECTORY, total=len(doc), verified=len(rows), returned=len(results),
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped), paging_complete=True, note=NOTE)
        if not results:
            return error_envelope(6 if skipped else 2, "No verified destination match. Check " + DIRECTORY, meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, IndexError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify Smartraveller data: {exc}", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(OWNER, URL, "Retrieved " + m["retrieved_at"], m["note"], sep="\n")
        print(m["returned"], "matches,", m["verified"], "verified destinations from", m["total"], "feed entries")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in doc["results"]:
            print(r["destination"], r["region"], r["overall"], "Updated", r["updated"],
                  "(over 90 days old)" if r["older_than_90_days"] else "")
            print(r["latest_update"], r["advice"], r["advice_levels"], r["url"], sep="\n")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
