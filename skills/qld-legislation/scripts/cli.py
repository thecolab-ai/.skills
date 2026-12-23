#!/usr/bin/env python3
"""Read Queensland Legislation's recent publications by feed."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.legislation.qld.gov.au"
OWNER = "Office of the Queensland Parliamentary Counsel"
TERMS = "© The State of Queensland, CC BY 4.0 with exceptions"
FEEDS = {
    "bills": ("newbills", "Bills", "bill.first"),
    "as-made": ("newlegislation", "Acts and subordinate legislation", "asmade"),
    "in-force": ("newinforce", "In force", "inforce"),
}
ATOM = "{http://www.w3.org/2005/Atom}"
QLD = timezone(timedelta(hours=10))
SCOPE = ("Recent feed entries only. Publication dates do not establish commencement, "
         "passage or current legal status. The feed supplies no archive total.")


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
    if updated.utcoffset() != timedelta(hours=10):
        raise ValueError("Expected AEST update timestamp")
    return updated


def parse(text, kind, today):
    if "<!DOCTYPE" in text or "<!ENTITY" in text or "\ufffd" in text:
        raise ValueError("Unexpected XML declarations or encoding")
    root = ET.fromstring(text)
    key, label, version = FEEDS[kind]
    if (root.tag != ATOM + "feed" or field(root, "title") != "Queensland Legislation - What's New - " + label
            or field(root, "id").replace(":443/", "/") != ROOT + "/feed?id=" + key):
        raise ValueError("Wrong Queensland Legislation feed")
    if any(link.get("rel") == "next" for link in root.findall(ATOM + "link")):
        raise ValueError("Feed now paginated, coverage unknown")
    updated = stamp(root)
    if updated.date() > today:
        raise ValueError("Future Queensland feed update")
    rows = []
    seen = set()
    for entry in root.findall(ATOM + "entry"):
        identifier = field(entry, "id")
        if not re.fullmatch(r"[a-z0-9-]+", identifier):
            raise ValueError("Malformed publication ID")
        title = html.unescape(field(entry, "title")).strip()
        published = stamp(entry)
        content = re.sub("<[^>]+>", "", field(entry, "content")).strip()
        if (not content.startswith("Published:") or
                datetime.strptime(content[10:].strip(), "%d %B %Y").date() != published.date()):
            raise ValueError("Missing or inconsistent publication date")
        links = [child.get("href") for child in entry.findall(ATOM + "link") if child.get("rel") == "alternate"]
        if len(links) != 1 or not links[0]:
            raise ValueError("Expected one publication link")
        url = links[0].replace(":443/", "/")
        prefix = f"{ROOT}/view/html/{version}/"
        version_date = None
        if kind == "in-force":
            version_date = date.fromisoformat(url.removeprefix(prefix).split("/")[0]).isoformat()
            prefix += version_date + "/"
        if url != prefix + identifier or url in seen:
            raise ValueError("Unexpected or duplicate version link")
        seen.add(url)
        rows.append(dict(title=title, identifier=identifier, published=published.date().isoformat(),
                         feed=kind, url=url, version_date=version_date))
    if not rows or max(row["published"] for row in rows) != updated.date().isoformat():
        raise ValueError("Empty feed or newest publication missing")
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
        text = nzfetch.fetch_text(url, allowed_hosts={"www.legislation.qld.gov.au"},
                                  timeout=10, max_bytes=1_000_000)
        today = datetime.now(QLD).date()
        rows, updated = parse(text, args.feed, today)
    except (ValueError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))

    results = [r for r in rows if not args.title or args.title.strip().casefold() in r["title"].casefold()]
    meta = provenance(url, OWNER, licence=TERMS, latest_data=updated.isoformat())
    attribution = (f"Based on content from the Queensland Legislation website at {today:%d %B %Y}. "
                   f"For the latest information on Queensland Government legislation please go to {ROOT}.")
    meta.update(total=len(rows), matched=len(results), paging_complete=True, scope=SCOPE,
                oldest_published=min(r["published"] for r in rows), attribution=attribution)
    warnings = []
    if (today - updated.date()).days > 31:
        warnings.append("Feed last updated over 31 days ago. Freshness unknown.")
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
        print(f"{meta['matched']} of {meta['total']} entries in complete feed, updated {meta['latest_data']}")
        print(SCOPE)
        for warning in meta.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(f"{row['published']} AEST | {row['feed']} | {row['title']} ({row['identifier']})")
            if row["version_date"]:
                print("Linked version date:", row["version_date"])
            print(row["url"])
        print(f"{TERMS} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(meta["attribution"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
