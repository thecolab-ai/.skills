#!/usr/bin/env python3
"""Read Melbourne Cricket Ground dated event cards and a listed event's gate table."""
import unicodedata
import argparse
from datetime import datetime, date
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.mcg.org.au"
ROOT = "https://" + HOST
URL = ROOT + "/events"
OWNER = "Melbourne Cricket Ground"
ZONE = "Australia/Melbourne"
NOTE = ("Dated event cards on the events page only. Interactive calendar excluded. No independent total "
        "or update date. Missing or TBC gate times unknown. No ticket, cancellation or entry confirmation.")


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


def require(ok):
    if not ok:
        raise ValueError("Incomplete or inconsistent MCG listing or gate information")


def clean(markup):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", markup)).split())


def read_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=18, max_bytes=3000000,
        expect_json=False)
    expected, target = urlsplit(url), urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != expected.netloc
            or target.path.removesuffix("/") != expected.path.removesuffix("/") or target.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def fetch(url):
    page = read_page(url)
    require("</html>" in page and "\ufffd" not in page and not re.search(r"""rel\s*=\s*['"]next""", page, re.I))
    return page


def event_card(part, today):
    require(part.startswith(" data-card-event='"))
    data = json.loads(html.unescape(part.split("'")[1]))
    title, = re.findall(r'<div class="card-title">(.*?)</div>', part, re.S)
    name = clean(title)
    require(name and isinstance(data["eventName"], str) and name == clean(data["eventName"]))
    label = data["eventDate"]
    if label == "" and name in ("MCG Tours", "Australian Sports Museum", "Committee Room Restaurant"):
        require("View event details for" not in part)
        return None
    path, = re.findall(r'<a href="(/events/[^"]+)"[^>]*aria-label="View event details for ', part, re.S)
    (_, _, year, month, slug) = path.split("/")
    require(re.fullmatch(r"[a-z0-9-]+", slug))
    info = [clean(x) for x in re.findall(r'<div class="card-info-text">(.*?)</div>', part, re.S)]
    require(label and info and label == info[-1])
    stamp = datetime.strptime(year + " " + label, "%Y %A %B %d, %I:%M%p")
    require(stamp.strftime("%A") == label.split()[0] and stamp.strftime("%B").lower() == month)
    tags = re.findall(r'<div class="card-tags">(.*?)</div>', part, re.S)
    return dict(slug=slug, title=name, category=clean(tags[0]) if tags else None, notes=info[:-1],
                date=stamp.date().isoformat(), start_local=stamp.strftime("%H:%M"),
                past_date=stamp.date() < today, event_url=ROOT + path)


def listing(page, today, skipped=None):
    if skipped is None:
        skipped = []
    parts = page.split('<div class="card-event"')[1:]
    require(parts and len(parts) >= page.count("data-card-event=")
            and page.count('class="card-title"') <= len(parts))
    events = {}
    count = 0
    for position, part in enumerate(parts, 1):
        try:
            row = event_card(part, today)
        except (ValueError, KeyError, TypeError, IndexError):
            title = re.search(r'<div class="card-title">(.*?)</div>', part, re.S)
            label = clean(title[1]) if title else clean(part.partition(">")[2])[:100]
            skipped.append(dict(kind="card", position=position, title=label))
            continue
        if row is not None:
            events.setdefault(row["slug"], []).append((position, row))
            count += 1
    require(count <= page.count("View event details for ") <= count + len(skipped))
    rows = []
    for group in events.values():
        # A promotion may omit the category badge shown on another copy.
        first = next((row for _, row in group if row["category"]), group[0][1])
        if all(dict(row, category=row["category"] or first["category"]) == first for _, row in group):
            rows.append(first)
        else:
            for position, row in group:
                skipped.append(dict(kind="card", position=position, title=row["title"], slug=row["slug"]))
    require(any(not e["past_date"] for e in rows))
    return sorted(rows, key=lambda e: (e["date"], e["start_local"])), count


def gates(page, row, skipped=None):
    if skipped is None:
        skipped = []
    require(f'<link href="{row["event_url"]}" rel="canonical"' in page)
    heading, = re.findall(r'<h1 class="event-banner-heading">(.*?)</h1>', page, re.S)
    day, = re.findall(r'<div class="event-banner-date">(.*?)</div>', page, re.S)
    clock, = re.findall(r'<div class="event-banner-time">(.*?)</div>', page, re.S)
    stamp = datetime.strptime(clean(day) + " " + clean(clock), "%A %B %d, %Y %I:%M%p")
    require(clean(heading).endswith(row["title"]) and stamp.strftime("%A") == clean(day).split()[0]
            and stamp.date().isoformat() == row["date"] and stamp.strftime("%H:%M") == row["start_local"])
    gate_id = r'(?:gates|gate-opening-times)'
    if not re.search(rf'(?:id="|href="#){gate_id}"', page) and '<section id="tickets"' in page:
        return None
    sections = re.findall(rf'<section id="{gate_id}"[^>]*>(.*?)</section>', page, re.S)
    require(len(sections) == 1)
    section = sections[0]
    intros = re.findall(r'<div class="richtext-table-intro">(.*?)</div>', section, re.S)
    row["gate_notes"] = [clean(s) for s in intros if clean(s) not in ("", "Gates open at:")]
    row["gate_notes"].extend(clean(p) for block in re.findall(
        r'<div class="richtext-table-content rich-text-spacing">(.*?)</div>', section, re.S)
        for p in re.findall(r'<p\b[^>]*>(.*?)</p>', block, re.S) if clean(p))
    items = section.split('<div class="table-simple-item">')[1:]
    require(len(items) >= max(section.count('class="item-title"'), section.count('class="item-description"')))
    rows = []
    for position, item in enumerate(items, 1):
        match = re.match(
            r'\s*<div class="table-simple-item-col main-col">\s*'
            r'<div class="item-title">(.*?)</div>\s*<div class="item-description">(.*?)</div>\s*</div>\s*'
            r'<div class="table-simple-item-col secondary-col">(.*?)</div>\s*</div>', item, re.S)
        if not match or not clean(match[1]) or not clean(match[2]):
            skipped.append(dict(kind="gate", position=position, title=clean(item)[:100]))
            continue
        rows.append(dict(label=clean(match[1]), description=clean(match[2]), timing=clean(match[3]) or None))
    require(rows)
    return rows


def matches_title(row, query):
    # The published URL also carries competition names and round numbers.
    return (any(query in plain(s) for s in (row["title"], row["category"], *row["notes"]))
            or f" {query} " in f" {plain(row['slug'])} ")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", help="event title, category, notes or words in the event slug")
    parser.add_argument("--date", help="local date YYYY-MM-DD")
    parser.add_argument("--event", help="exact event slug to fetch the gate table")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.date is not None:
            try:
                if date.fromisoformat(args.date).isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise Invalid("Use YYYY-MM-DD")
        query = plain(args.title)
        if (args.title is not None and not query) or (args.event is not None and not args.event.strip()):
            raise Invalid("Use nonblank filters")
        skipped = []
        entries, cards = listing(fetch(URL), datetime.now(ZoneInfo(ZONE)).date(), skipped)
        rows = [r for r in entries if (not query or matches_title(r, query))
                and (not args.date or r["date"] == args.date) and (not args.event or r["slug"] == args.event)]
        if entries and not rows:
            if skipped:
                raise ValueError(f"Cannot verify match. Skipped {len(skipped)}: {skipped}")
            raise Invalid("No matching dated cards. Other events unknown.")
        if args.event and rows:
            row, = rows
            if row["past_date"]:
                raise Invalid("Past event. Gate details unavailable.")
            row["gates"] = gates(fetch(row["event_url"]), row, skipped)
        meta = provenance(URL, OWNER, licence="Copyright Melbourne Cricket Ground",
                          latest_data=max((r["date"] for r in rows), default=None))
        meta.update(total=len(entries), dated_cards=cards, returned=len(rows), paging_finished=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    timezone=ZONE, note=NOTE)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message, retry = (4 if isinstance(exc, nzfetch.Blocked) else 5), str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        code, message = 6, f"Could not verify MCG events ({exc})"
    return error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(f"{m['returned']}/{m['total']} events from {m['dated_cards']} dated cards", ZONE)
        print(m["note"])
        if m["skipped_count"]:
            print("Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print("Past date" if row["past_date"] else "", row["date"], row["start_local"],
                  row["category"] or "", row["title"], *row["notes"], row["event_url"])
            if "gates" in row and row["gates"] is None:
                print("Gate times unknown. No Gates section listed.")
            for item in row.get("gates") or []:
                print(item["label"], item["description"], item["timing"] or "no time listed", sep=" | ")
            for note in row.get("gate_notes", []):
                print("MCG gate note:", note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
