#!/usr/bin/env python3
"""Read the Perth Farmer Jack's directory or a single store's trading hours."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.farmerjacks.com.au"
BASE = f"https://{HOST}/stores/"
OWNER = "Farmer Jack's Supermarkets"
WA = "Australia/Perth"


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def modified(doc, url, now):
    if (doc.count("</html>") != 1 or "\ufffd" in doc or 'rel="next"' in doc
            or f'<link rel="canonical" href="{url}"' not in doc):
        raise ValueError("Incomplete, paginated or mismatched store page")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', doc)
    date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not date.tzinfo or not timedelta(0) <= now - date <= timedelta(days=365):
        raise ValueError(f"Store page timestamp missing zone, in future or over one year old ({stamp})")
    return stamp


def check_address(address, suburb):
    if not re.search(r"\b" + re.escape(suburb) + r" WA 6\d{3}$", address, re.I):
        raise ValueError("Missing address or mismatched suburb")
    return address


def directory(doc):
    cards = doc.split('class="et_pb_blurb_container">')[1:]
    if not cards or doc.count(">MORE</a>") != len(cards):
        raise ValueError("Missing or incomplete store directory")
    rows = []
    for card in cards:
        title, = re.findall(r"<h4[^>]*>(.*?)</h4>", card.split("</div>")[0], re.S)
        suburb = text(title).title()
        address, = re.findall(r'class="et_pb_blurb_description">(.*?)</div>', card, re.S)
        link = BASE + suburb.lower().replace(" ", "-") + "/"
        if not re.fullmatch(r"[A-Za-z ]+", suburb) or f'href="{link}">MORE</a>' not in card:
            raise ValueError("Missing or mismatched store link")
        rows.append({"suburb": suburb, "address": check_address(text(address), suburb), "url": link})
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate store")
    return rows


def detail(doc, suburb):
    heading = " ".join(text(s) for s in re.findall(r"<h1[^>]*>(.*?)</h1>", doc, re.S))
    if heading.replace("’", "'").casefold() != "farmer jack's " + suburb.casefold():
        raise ValueError("Unexpected store heading")
    location, = re.findall(r"<h3>FIND US</h3>(.*?)</div>", doc, re.S)
    # Some pages append a call link to the address paragraph.
    address = re.split("Call us on", text(location), flags=re.I)[0].strip()
    block, = re.findall(r"<h3>TRADING HOURS</h3>(.*?)</div>", doc, re.S)
    if "<div" in block or not re.search(r"\d\s*(am|pm)\b", text(block), re.I):
        raise ValueError("Missing store times")
    parts = [text(line) for line in re.split(r"<br\s*/?>|</p>", block) if text(line)]
    return {"suburb": suburb, "address": check_address(address, suburb), "trading_hours": parts}


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    stores = commands.add_parser("stores", help="List all store addresses", allow_abbrev=False)
    hours = commands.add_parser("hours", help="Read one store's trading hours", allow_abbrev=False)
    hours.add_argument("suburb", help="Exact suburb from stores")
    for command in (stores, hours):
        command.add_argument("--json", action="store_true")
    url = BASE

    def meta():
        return provenance(url, OWNER, licence="Copyright Farmer Jack's Supermarkets. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if args.command == "hours":
            suburb = " ".join(args.suburb.split()).title()
            if len(suburb) > 60 or not re.fullmatch(r"[A-Za-z]+(?: [A-Za-z]+)*", suburb):
                raise InvalidInput("Use a suburb name from stores")
            url += suburb.lower().replace(" ", "-") + "/"
        doc = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=14, max_bytes=2_000_000)
        stamp = modified(doc, url, datetime.now(timezone.utc))
        rows = directory(doc) if args.command == "stores" else [detail(doc, suburb)]
        return result_envelope(rows, {**meta(), "latest_data": stamp, "date_basis": "page modified",
                                      "timezone": WA, "total": len(rows), "returned": len(rows),
                                      "paging_complete": True, "partial": False})
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: blocked. Try a home connection. {exc}", meta(), retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited and url != BASE:
            return error_envelope(2, "Store not found. Use an exact suburb from stores.", meta())
        return error_envelope(5, f"network error: try a home connection. {exc}", meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Farmer Jack's store page: {exc}", meta())


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{info['source_url']} • page modified {info['latest_data']} • retrieved {info['retrieved_at']}")
        print(info["total"], "store(s) •", WA)
        for row in data["results"]:
            print(row["suburb"], "•", row["address"])
            if "trading_hours" in row:
                print(*row["trading_hours"], sep="\n")
            else:
                print(row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
