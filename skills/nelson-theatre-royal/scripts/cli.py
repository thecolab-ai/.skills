#!/usr/bin/env python3
"""Read the Theatre Royal Nelson programme and advertised ticket tiers."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import unquote

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

# Catch both rel tokens and numbered continuations of the current URL.
NEXT_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'>]*\s)?)?next(?=[\s"'/>])"""
    r"""|\shref\s*=\s*["']?\?paged?=(?:[2-9]|[1-9]\d+)\b""", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


ROOT = "https://www.theatreroyalnelson.co.nz/"
OWNER = "Theatre Royal Nelson"
EVENT = re.escape(ROOT) + r"event/([a-z0-9-]+)/"
RIGHTS = "© Theatre Royal Nelson. No open licence identified."


def date_span(value):
    first, separator, final = value.partition(" - ")
    if separator and len(first.split()) == 2:
        first += " " + final.split()[-1]
    start, end = [datetime.strptime(s, "%d %b %Y").date() for s in (first, final or first)]
    if end < start:
        raise ValueError("Reversed programme dates")
    return start.isoformat(), end.isoformat()


def venue(page):
    footer = page.split("Our box office is open:", 1)[-1].partition("</h6>")[2]
    match = re.match(r'(?:\s*</?div\b[^>]*>)*\s*<a\b[^>]*href="tel:([^"]+)"[^>]*>(.*?)</a>'
                     r'\s*<div\b[^>]*>\s*<span\b[^>]*>\s*<p>([^<]+)</p>', footer, re.S)
    if match:
        phone, address = clean(match[2]), clean(match[3])
        if (re.fullmatch(r"[+() 0-9-]+", phone) and phone == unquote(match[1])
                and re.search(r"\bNelson \d{4}$", address)):
            return phone, address
    return None, None


def programme(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or NEXT_LINK.search(page) or re.search(r'/page/2/|>Load more<', page, re.I):
        raise ValueError("Partial programme or new pagination")
    messages = [clean(x) for x in re.findall(r'<div [^>]*class="[^"]*homepage-message[^"]*"[^>]*>(.*?)</div>', page, re.S)]
    hours, = re.findall(r"<h6[^>]*>(Our box office is open:.*?)</h6>", page, re.S)
    prefix, *blocks = re.split(r'<a [^>]*class="ct-link show_image-wrap" ', page)
    if not blocks and re.search(r"service unavailable|unable to load|failed to load|under maintenance", clean(page), re.I):
        raise ValueError("Programme unavailable")
    if (not blocks and not any(messages) or "show_image-wrap" in prefix or "/event/" in prefix
            or page.count('class="ct-headline events-list-title"') > len(blocks)):
        raise ValueError("Missing or incomplete event cards")
    # A slug must identify just one card, even when the first copy parses cleanly.
    links = Counter(slug for block in blocks for slug in set(re.findall(r'href="' + EVENT + '"', block)))
    shows, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        try:
            row = show_card(block, today)
            if links[row["show"]] != 1:
                raise ValueError("Duplicate show")
            shows.append(row)
        except (ValueError, IndexError):
            heading = re.search(r'class="ct-headline events-list-title"[^>]*>(.*?)</h\d>', block, re.S)
            slug = re.search(r'href="' + EVENT + '"', block)
            name = clean(heading[1]) if heading else ""
            skipped.append(name or (slug[1] if slug else f"show card {pos}"))
    return shows, [s for s in messages if s], clean(hours), skipped


def show_card(block, today):
    anchors = re.findall(r'href="' + EVENT + r'"[^>]*>(.*?)</a>', block, re.S)
    if len(anchors) != 3 or len({slug for slug, _ in anchors}) != 1:
        raise ValueError("Mismatched event links")
    slug, badge = anchors[0]
    if "events-list-title" not in anchors[1][1] or "ct-code-block" not in anchors[2][1]:
        raise ValueError("Changed title or date")
    title, period = clean(anchors[1][1]), clean(anchors[2][1])
    if not title or not period:
        raise ValueError("Missing event name or date")
    start, end = date_span(period)
    return dict(show=slug, title=title, label=clean(badge) or None, dates=period, first_date=start,
                last_date=end, past_date=end < today.isoformat(), url=ROOT + "event/" + slug + "/")


LIST_OPEN = re.compile(r'\s*<div\b[^>]*\sclass="(?:[^"]*\s)?oxy-dynamic-list(?:\s[^"]*)?"[^>]*>')


def list_rows(block):
    """Split direct children of the repeated list so missing fields cannot shift later rows."""
    opening = LIST_OPEN.match(block)
    offset = opening.end() if opening else 0
    depth, start = 0, offset
    rows = []
    for tag in re.compile(r'</?div\b[^>]*>').finditer(block, offset):
        if depth == 0 and clean(block[start:tag.start()]):
            raise ValueError("Unexpected text in list")
        depth += -1 if tag[0].startswith("</") else 1
        end = tag.end()
        if depth < 0:
            return rows, clean(block[end:])
        if depth == 0:
            rows.append(block[start:end])
            start = end
    if depth or opening or clean(block[start:]):
        raise ValueError("Incomplete list")
    return rows, ""


def prices(block, skipped):
    if not LIST_OPEN.match(block):
        raise ValueError("No verifiable ticket table")
    parts, fees = list_rows(block)
    if fees and "fee" not in fees.lower():
        raise ValueError("Unexpected ticket notes")
    rows = []
    for pos, part in enumerate(parts, 1):
        fields = [(k, clean(v)) for k, v in re.findall(
            r'<div [^>]*class="ct-text-block show-ticket-([a-z]+)"[^>]*>(.*?)</div>', part, re.S)]
        label = fields[0][1] if fields and fields[0][0] == "type" else ""
        keys = [k for k, _ in fields]
        amount = fields[1][1].replace("$ ", "$") if len(fields) >= 2 else ""
        if (not label or keys not in (["type", "price"], ["type", "price", "description"])
                or not re.fullmatch(r"\$\d+(?:\.\d{1,2})?", amount)
                or clean(part) != " ".join(v for _, v in fields if v)):
            skipped.append(f"ticket {pos} ({label})" if label else f"ticket {pos}")
            continue
        comment = fields[2][1] if len(fields) == 3 else None
        rows.append(dict(ticket=label, price=amount, condition=comment or None))
    if parts and not rows:
        raise ValueError("No verifiable ticket tiers")
    return rows, fees or None


def details(page, show, skipped):
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    event, = [e for script in scripts for e in json.loads(script) if isinstance(e, dict) and e.get("@type") == "Event"]
    if (NEXT_LINK.search(page) or clean(title) != show["title"] or event["url"] != show["url"] or "</html>" not in page
            or "This show has finished" in page or event["eventStatus"] != "https://schema.org/EventScheduled"):
        raise ValueError("Finished show or conflicting event identity or status")
    for field, key in (("startDate", "first_date"), ("endDate", "last_date")):
        stamp = datetime.fromisoformat(event[field])
        if not stamp.tzinfo or stamp.astimezone(nztime.NZ).date().isoformat() != show[key]:
            raise ValueError("Event dates disagree with programme")
    body, = re.findall(r">Show Times</h6>(.*?)<div [^>]*class=\"ct-div-block show-content", page, re.S)
    schedule, price_block = re.split(r"<h6[^>]*>Ticket Prices</h6>", body)
    times, *duration = re.split(r"<h6[^>]*>Duration</h6>", schedule)
    parts, extra = list_rows(times)
    if extra or len(duration) > 1 or (not parts and times.strip()):
        raise ValueError("Unexpected show times")
    slots = []
    for pos, part in enumerate(parts, 1):
        pair = [clean(s) for s in re.findall(r"<span\b[^>]*>(.*?)</span>", part, re.S)]
        if len(pair) != 2 or not all(pair) or clean(part) != " ".join(pair):
            skipped.append(f"time {pos} ({clean(part)})")
            continue
        slots.append(dict(label=pair[0], time=pair[1]))
    if parts and not slots:
        raise ValueError("No verifiable show times")
    tickets, fees = prices(price_block, skipped)
    return dict(times=slots,
                duration=clean(duration[0]) if duration else None, tickets=tickets, fee_note=fees)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.theatreroyalnelson.co.nz"},
                                        timeout=12, max_bytes=700000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    return raw.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    lookup = parser.add_mutually_exclusive_group()
    lookup.add_argument("--find", help="Title fragment in the current programme")
    lookup.add_argument("--show", help="Exact show slug from the programme")
    parser.add_argument("--json", action="store_true")
    url, owner = ROOT, OWNER
    try:
        args = parser.parse_args(argv)
        if args.show is not None and not re.fullmatch("[a-z0-9-]+", args.show):
            raise InputError("Use a show slug from the programme")
        term = plain(args.find)
        if args.find is not None and not term:
            raise InputError("Enter part of a show title")
        page = fetch(ROOT)
        shows, notices, hours, skipped = programme(page, nztime.now().date())
        phone, address = venue(page)
        total = len(shows) + len(skipped)
        rows = [s for s in shows if (not args.show or s["show"] == args.show) and term in plain(s["title"])]
        if not rows and (skipped or (not shows and (term or args.show))):
            raise ValueError("Cannot verify a match in an incomplete programme")
        if shows and not rows:
            raise InputError("No matching show in this programme")
        if args.show and rows:
            if rows[0]["past_date"]:
                raise ValueError("Listed dates have passed")
            url = rows[0]["url"]
            time.sleep(3.1)
            rows[0].update(details(fetch(url), rows[0], skipped))
        meta = provenance(url, owner, licence=RIGHTS, latest_data=max((s["last_date"] for s in rows), default=None))
        meta.update(programme_url=ROOT, total=total, returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    notices=notices, box_office=hours, box_office_phone=phone, venue_address=address,
                    timezone="Pacific/Auckland",
                    warning="Latest listed show date only. Update date, availability and final fees unknown. "
                            "Prices as printed in dollars. Check box office notices and past_date.")
        if not shows:
            meta["warning"] = "No shows listed. Programme unknown. Check with the box office for availability."
        elif args.show:
            if not rows[0]["times"]:
                meta["warning"] += " No show times listed. Times unknown."
            if not rows[0]["tickets"]:
                meta["warning"] += " No ticket prices listed. Prices unknown."
        data = result_envelope(rows, meta)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify Nelson programme: {exc}"
        if code == 4:
            message += ". The site can refuse cloud servers. Try a home connection."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, owner),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(meta["licence"], url, "retrieved", meta["retrieved_at"])
        print("Last show date", meta.get("latest_data", "unknown"), "Pacific/Auckland |", meta["warning"])
        print(meta["returned"], "of", meta["total"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(row["show"], row["title"], row["dates"], row["label"] or "", row["url"],
                  "Past date" if row["past_date"] else "", sep=" | ")
            if args.show and rows:
                for slot in row["times"]:
                    print(slot["label"], slot["time"])
                print("Duration", row["duration"] or "unknown")
                for ticket in row["tickets"]:
                    print(ticket["ticket"], ticket["price"], ticket["condition"] or "")
                print(row["fee_note"] or "Additional fees unknown")
        print(hours, *notices, sep="\n")
        if phone:
            print(phone, address, sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
