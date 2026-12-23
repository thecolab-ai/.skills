#!/usr/bin/env python3
"""Read one NSW and ACT Find a Feed category or service listing."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "findafeed.uca.org.au"
ROOT = f"https://{HOST}/"
OWNER = "Uniting Church Synod of NSW and the ACT"
CATEGORIES = ("food-pantries", "food-vans", "soup-kitchens", "community-meals")
PREFIXES = (*CATEGORIES, "bill-crews-foundation")
LABELS = {"Where and when?": "where_when_cost", "Who can come?": "who_can_come",
          "How do I connect?": "how_to_connect"}
NOTICE = ("Current availability unknown. Directory listings may change. Find a Feed asks "
          "visitors to contact the service before travelling. NSW or ACT local times (AEST or AEDT), costs in AUD.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def text(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def valid_id(key):
    return key.partition("/")[0] in PREFIXES and re.fullmatch(r"[a-z-]+/[a-z0-9-]{1,200}", key)


def single(pattern, doc, name):
    matches = re.findall(pattern, doc, re.S)
    if len(matches) != 1 or not text(matches[0]):
        raise ValueError(f"Missing or ambiguous {name}")
    return matches[0]


def directory(doc, category):
    if f"<h1>{category.replace('-', ' ').title()}</h1>" not in doc:
        raise ValueError("Wrong service category")
    articles = re.findall(r"<article\b[^>]*>(.*?)</article>", doc, re.S)
    if not articles or len(articles) != doc.count("<article") or len(articles) != doc.count("</article>"):
        raise ValueError("Incomplete listing cards")
    rows = []
    for article in articles:
        link = single(r'<a href="/([^"]+)/"[^>]*>', article, "listing link")
        title = text(single(r"<h3[^>]*>(.*?)</h3>", article, "name"))
        summary = text(single(r"<p\b[^>]*>(.*?)</p>", article, "summary"))
        if not valid_id(link):
            raise ValueError("Unexpected service ID")
        rows.append({"id": link, "name": title, "summary": summary, "url": ROOT + link + "/"})
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate service ID")
    return rows


def detail(doc, today):
    row = {"name": text(single(r"<h1\b[^>]*>(.*?)</h1>", doc, "service heading"))}
    fields = re.findall(r'<li class="[^"]*\bactivity-field">(.*?)</li>', doc, re.S)
    if not fields or len(fields) != doc.count('activity-field"'):
        raise ValueError("Incomplete service page")
    for block in fields:
        label = text(single(r"<strong\b[^>]*>(.*?)</strong>", block, "label"))
        if label not in LABELS or LABELS[label] in row:
            raise ValueError("Changed or repeated service field")
        fragment = single(r'<div class="rich-text-block">(.*?)</div>', block, label)
        lines = html.unescape(re.sub(r"<br\s*/?>|</p>", "\n", fragment))
        row[LABELS[label]] = "\n".join(line for line in (text(s) for s in lines.splitlines()) if line)
    if not row.get("where_when_cost"):
        raise ValueError("Missing service location or schedule")
    for key in LABELS.values():
        row.setdefault(key, None)
    dates = re.findall(r"^Date:\s*(.*)$", row["where_when_cost"], re.M)
    row["service_date"] = None
    if dates:
        if len(dates) != 1 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dates[0]):
            raise ValueError("Ambiguous service date")
        if date.fromisoformat(dates[0]) < today:
            raise ValueError("Published service date has passed")
        row["service_date"] = dates[0]
    return row


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", allow_abbrev=False)
    listing.add_argument("category", choices=CATEGORIES)
    listing.add_argument("--match", help="Substring of the service heading, including the suburb")
    details = commands.add_parser("details", allow_abbrev=False)
    details.add_argument("id", help="Service ID from list")
    for sub in (listing, details):
        sub.add_argument("--json", action="store_true")
    url = ROOT

    def meta():
        return provenance(url, OWNER, licence="No open licence identified")

    try:
        args = parser.parse_args(argv)
        if args.command == "list":
            if args.match is not None and not args.match.strip():
                raise InvalidInput("Use a nonempty suburb or name")
            url += args.category + "/"
        else:
            if not valid_id(args.id):
                raise InvalidInput("Copy the full service ID from list")
            url += args.id + "/"
        doc = nzfetch.fetch_text(url, timeout=12, max_bytes=1_500_000, allowed_hosts={HOST})
        if (not doc.rstrip().endswith("</html>") or "\ufffd" in doc or 'rel="next"' in doc
                or f'<meta property="og:url" content="{url}">' not in doc):
            raise ValueError("Mismatched, paged or truncated Find a Feed page")
        if args.command == "list":
            cards = directory(doc, args.category)
            query = (args.match or "").strip().casefold()
            rows = [r for r in cards if query in r["name"].casefold()]
            total = len(cards)
            if not rows:
                raise InvalidInput(f"No matching service name among {total} listed in {args.category}")
            warning = NOTICE + " Summaries only. Check details for dates, costs and access conditions."
        else:
            rows = [detail(doc, datetime.now(ZoneInfo("Australia/Sydney")).date())]
            total = 1
            warning = NOTICE
        return result_envelope(rows, {**meta(), "updated_at": None, "page_total": total, "returned": len(rows),
                                      "paging_complete": True, "warning": warning})
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney timezone unavailable", meta())
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: blocked: {exc}", meta(), retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited and args.command == "details":
            return error_envelope(2, "Unknown or removed service ID", meta())
        return error_envelope(5, f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Find a Feed page: {exc}", meta())


def main(argv):
    output = request(argv)
    if "--json" in argv:
        print(json.dumps(output, ensure_ascii=False))
    elif "error" in output:
        print(output["error"]["message"], file=sys.stderr)
    else:
        info = output["meta"]
        print(f"{info['source_url']} • retrieved {info['retrieved_at']} • update date unknown")
        print(f"{info['returned']} of {info['page_total']} listings • {info['warning']}")
        for row in output["results"]:
            print(row["name"])
            if "id" in row:
                print(row["summary"], row["id"], row["url"], sep="\n")
            else:
                for label, key in LABELS.items():
                    print(label, row[key] or "Unknown")
    return output.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
