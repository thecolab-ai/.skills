#!/usr/bin/env python3
"""Read Tasmanian Legislation's recent publications by feed."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.legislation.tas.gov.au"
OWNER = "Tasmanian Government"
TERMS = "© The State of Tasmania, CC BY 4.0 with exceptions"
FEEDS = {
    "acts": ("act-year", "Tasmanian Royal Assents for the last year"),
    "rules": ("sr-year", "Tasmanian Statutory Rules Gazetted in the last year"),
}
ATOM = "{http://www.w3.org/2005/Atom}"
SCOPE = ("Last year's feed only. Publication dates do not establish commencement "
         "or current legal status. The feed supplies no archive total.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def field(node, name):
    found = node.findall(ATOM + name)
    if len(found) != 1 or not (found[0].text or "").strip() or len(found[0]):
        raise ValueError(f"Missing or changed Atom {name}")
    return found[0].text.strip()


def stamp(node):
    updated = datetime.fromisoformat(field(node, "updated"))
    if updated.utcoffset() not in (timedelta(hours=10), timedelta(hours=11)):
        raise ValueError("Expected an Australian eastern offset")
    return updated


def parse(text, kind, today):
    if "<!DOCTYPE" in text or "<!ENTITY" in text or "\ufffd" in text:
        raise ValueError("Unexpected XML declarations or encoding")
    root = ET.fromstring(text)
    key, label = FEEDS[kind]
    if (root.tag != ATOM + "feed" or field(root, "title") != label
            or field(root, "id").replace(":443/", "/") != ROOT + "/feed?id=" + key):
        raise ValueError("Wrong Tasmanian Legislation feed")
    if any(link.get("rel") == "next" for link in root.findall(ATOM + "link")):
        raise ValueError("Feed now paginated, coverage unknown")
    updated = stamp(root)
    if not today - timedelta(days=2) <= updated.date() <= today:
        raise ValueError("Stale or future Tasmanian feed timestamp")
    rows = []
    seen = set()
    for entry in root.findall(ATOM + "entry"):
        identifier = field(entry, "id")
        if not re.fullmatch(key.split("-")[0] + r"-[0-9]{4}-[0-9]+", identifier):
            raise ValueError("Malformed publication ID")
        title = html.unescape(field(entry, "title")).strip()
        published = stamp(entry)
        if not updated.date() - timedelta(days=366) <= published.date() <= updated.date():
            raise ValueError("Publication outside annual feed window")
        content = field(entry, "content")
        if (not content.startswith("Published:") or
                datetime.strptime(content[10:].strip(), "%d %B %Y").date() != published.date()):
            raise ValueError("Missing or inconsistent publication date")
        links = [child.get("href") for child in entry.findall(ATOM + "link") if child.get("rel") == "alternate"]
        if len(links) != 1 or not links[0]:
            raise ValueError("Expected one publication link")
        url = links[0].replace(":443/", "/")
        prefix = f"{ROOT}/view/html/inforce/"
        version_date = date.fromisoformat(url.removeprefix(prefix).split("/")[0]).isoformat()
        prefix += version_date + "/"
        if url != prefix + identifier or identifier in seen:
            raise ValueError("Unexpected or duplicate version link")
        seen.add(identifier)
        rows.append(dict(title=title, identifier=identifier, published=published.date().isoformat(),
                         feed=kind, url=url, version_date=version_date))
    if not rows or len(rows) != len(root.findall(".//" + ATOM + "entry")):
        raise ValueError("Empty feed or unexpected entries")
    return rows, updated


def run(argv):
    url = ROOT + "/"
    parser = Parser(description=__doc__)
    command = parser.add_subparsers(required=True).add_parser("recent")
    command.add_argument("feed", choices=FEEDS)
    command.add_argument("--title", help="case-insensitive substring")
    command.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        url = ROOT + "/feed?id=" + FEEDS[args.feed][0]
        if args.title is not None and not args.title.strip():
            raise InputError("Supply a non-blank title phrase")
        text = nzfetch.fetch_text(url, allowed_hosts={"www.legislation.tas.gov.au"},
                                  timeout=10, max_bytes=1_000_000)
        today = datetime.now(ZoneInfo("Australia/Hobart")).date()
        rows, updated = parse(text, args.feed, today)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Hobart timezone data unavailable", provenance(url, OWNER, licence=TERMS))
    except (ValueError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))

    results = [r for r in rows if not args.title or args.title.strip().casefold() in r["title"].casefold()]
    meta = provenance(url, OWNER, licence=TERMS, latest_data=max(r["published"] for r in rows))
    attribution = (f"Based on material from the Tasmanian Legislation website at {today:%d %B %Y}. "
                   f"For the latest information on Tasmanian Government legislation please go to www.legislation.tas.gov.au.")
    meta.update(total=len(rows), matched=len(results), paging_complete=True, scope=SCOPE,
                feed_updated=updated.isoformat(), timezone="Australia/Hobart",
                oldest_published=min(r["published"] for r in rows), attribution=attribution)
    warnings = []
    if (today - date.fromisoformat(meta["latest_data"])).days > 90:
        warnings.append("Newest publication over 90 days old. Freshness unknown.")
    if not results:
        warnings.append("No matching title in this feed. Other publications unknown.")
    if warnings:
        meta["warnings"] = warnings
    return result_envelope(results, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['matched']} of {meta['total']} entries in feed, newest publication {meta['latest_data']}")
        print(SCOPE)
        for warning in meta.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(f"{row['published']} (Tasmania) | {row['feed']} | {row['title']} ({row['identifier']})")
            print("Linked version date:", row["version_date"])
            print(row["url"])
        print(f"{TERMS} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(meta["attribution"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
