#!/usr/bin/env python3
"""Read one SkyBus Express service's advertised fare tables."""
import unicodedata
import argparse
from collections import Counter
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.skybus.com.au"
BASE = "https://" + HOST + "/"
LICENCE = "Copyright SkyBus. No open licence stated."
SERVICES = ("melbourne-city", "avalon-city", "sunshine", "eastern", "peninsula", "hobart", "launceston")
ZONED = {"avalon-city", "eastern", "peninsula"}
WARNING = "Advertised fares only. No effective date shown, currency of prices unknown. Check before travel."
WITHDRAWN = re.compile(r"<(?:del|s|strike)\b|<[^>]*\shidden\b|line-through|display\s*:\s*none"
                       r"|visibility\s*:\s*(?:hidden|collapse)", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def elements(tag, fragment, *, outer=False):
    parts = [m[0] if outer else m[1] for m in re.finditer(fr"<{tag}\b[^>]*>(.*?)</{tag}>", fragment, re.S)]
    if len(parts) != len(re.findall(fr"<{tag}\b", fragment)) or len(parts) != fragment.count(f"</{tag}>"):
        raise ValueError(f"Incomplete {tag}")
    return parts


def amount(cell, label):
    m = re.fullmatch(r"\$([0-9]+\.\d\d) " + label, clean(cell), re.I)
    if not m:
        raise ValueError(f"Unclear {label} price")
    return m[1]


def fare(tr, ticket, labels, zone, heading, locations, contactless):
    tr = re.sub(r'<strike class="price-regular">\$[0-9]+\.\d\d</strike>', "", tr)
    cells = elements("td", tr)
    if len(cells) != len(labels) + (0 if contactless else 1):
        raise ValueError("Unexpected fare row length")
    kind = cells.pop(0)
    title, = elements("strong", kind)
    description = clean(kind).removeprefix(ticket).strip()
    if (not ticket or clean(title) != ticket or not description or "\ufffd" in tr
            or WITHDRAWN.search(tr)):
        raise ValueError("Unverified ticket")
    if zone and clean(cells.pop(0)) not in (heading, zone):
        raise ValueError("Destination mismatch")
    one_way = amount(cells[0], "one way")
    back = None
    if not contactless and ticket != "10 trip":
        back = amount(cells[1], "return")
    elif clean(cells[1]):
        raise ValueError("Unexpected return price")
    return dict(table=labels[0], zone=zone, heading=heading, destinations=locations,
                ticket=ticket, description=description, one_way_aud=one_way, return_aud=back)


def table_rows(table, zone, heading, locations, contactless, skipped):
    header, *body = elements("tr", table, outer=True)
    labels = [clean(x) for x in elements("th", header)]
    expected = ["Destination"] if zone else []
    categories = {"Onboard contactless ticketing"} if contactless else {
        "Fares", "App, online & walk-up (Self-serve kiosks) fares"}
    if (not body or len(labels) != 3 + bool(zone) or labels[1:-2] != expected or labels[-2] != "One way"
            or labels[-1] not in (("",) if contactless else ("Return", "Round trip"))
            or labels[0] not in categories):
        raise ValueError("Unexpected fare columns")
    if zone and (not heading or (len(locations) == 1 and locations[0] != heading)):
        raise ValueError("Destination heading mismatch")
    names = [re.search(r"<strong\b[^>]*>(.*?)</strong>", tr, re.S) for tr in body]
    tickets = [clean(name[1]) if name else "" for name in names]
    counts = Counter(plain(t.rstrip("*")) for t in tickets)
    if "Adult" not in tickets and all(tickets) and len(counts) == len(tickets):
        raise ValueError("Missing adult ticket")
    for pos, (tr, ticket) in enumerate(zip(body, tickets), 1):
        try:
            if counts[plain(ticket.rstrip("*"))] > 1:
                raise ValueError("Repeated ticket")
            yield fare(tr, ticket, labels, zone, heading, locations, contactless)
        except ValueError as exc:
            skipped.append(dict(table=labels[0], zone=zone, destinations=locations, position=pos,
                                ticket=ticket or None, reason=str(exc)))


def parse(page, route, skipped=None):
    page = visible_html(page, prices=True, retain_hidden=r'<(?:tr|li|span)\b')
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    title, = elements("h1", page)
    if (clean(title).casefold() != route.replace("-", " ") + " express fares"
            or "</html>" not in page
            or re.search(r"unavailable|under maintenance|unable to load|failed to load",
                         re.sub(r"<tr\b.*?</tr>", "", page, flags=re.S), re.I)
            or re.search(r"""pagination|\srel\s*=\s*['"]?next\b|load more|effective from""", page, re.I)):
        raise ValueError("Wrong service, changed dates or incomplete fare page")
    zones = {}
    for option in elements("option", page, outer=True):
        location = clean(option)
        zone = re.search(r'\sdata-zone="([^"]+)"', option.split(">", 1)[0])
        if not zone:
            if route in ZONED and location not in ("", "Choose location"):
                raise ValueError("Unrecognised destination selector")
            continue
        if not location or any(location in items for items in zones.values()):
            raise ValueError("Ambiguous stop")
        zones.setdefault(zone[1], []).append(location)
    headings = re.findall(r'<div class="fares-by-zone fare-zone-([A-Z0-9]+)">\s*<h3>(.*?)</h3>\s*<table', page, re.S)
    tables = elements("table", page)
    if (route in ZONED) != bool(zones) or set(zones) != {key for key, _ in headings} or len(zones) != len(headings):
        raise ValueError("Incomplete destination list")
    if len(tables) != (len(zones) or (2 if route == "hobart" else 1)):
        raise ValueError("Missing or additional fare table")
    rows = []
    for i, table in enumerate(tables):
        key, heading = headings[i] if zones else (None, "")
        rows.extend(table_rows(table, key, clean(heading) or None, zones.get(key, []),
                               route == "hobart" and i == 1, skipped))

    if not skipped and zones and len({frozenset(r["ticket"] for r in rows if r["zone"] == z) for z in zones}) != 1:
        raise ValueError("Different ticket sets across zones")
    notes = list(dict.fromkeys(clean(p) for p in elements("p", page) if clean(p).startswith("*")))
    if any(row["ticket"].endswith("*") for row in rows) and not any("Child" in note for note in notes):
        raise ValueError("Missing child fare note")
    details = re.findall(r'<h4>Fare information</h4>\s*<ul class="list">(.*?)</ul>', page, re.S)
    if route in ("peninsula", "eastern", "launceston") or details:
        info, = details
        if WITHDRAWN.search(info):
            raise ValueError("Unverified fare conditions")
        notes.extend(clean(li) for li in elements("li", info))
        if not any(n.startswith("Senior") for n in notes):
            raise ValueError("Missing senior conditions")
    return rows, notes


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=500_000)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def destination_rows(rows, destination, skipped=()):
    if destination is None:
        return rows
    term = plain(destination)
    # Resolve against every selector, even when its entire table was skipped.
    stops = {(r["zone"], plain(d)) for r in (*rows, *skipped) for d in r["destinations"]}
    zones = {z for z, d in stops if d == term}
    words = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)")
    if not zones:
        zones = {z for z, d in stops if words.search(d)}
    if len(zones) > 1:
        raise InputError("Several fare zones match. Supply a full destination name.")
    return [r for r in rows if r["zone"] in zones]


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("route", choices=SERVICES, type=lambda s: plain(s).replace(" ", "-"))
    parser.add_argument("--ticket", help="ticket name, Family for both family tickets, optional trailing asterisk")
    parser.add_argument("--destination", help="selector name or words identifying one fare zone")
    parser.add_argument("--json", action="store_true")
    url = BASE + "fares/"
    try:
        args = parser.parse_args(argv)
        url = BASE + args.route + "-express/fares/"
        if args.destination is not None and args.route not in ZONED:
            raise InputError("This service has no destination selector")
        ticket = plain(args.ticket.strip().removesuffix("*")) if args.ticket is not None else None
        if ticket == "" or (args.destination is not None and not plain(args.destination)):
            raise InputError("Supply non-blank ticket and destination names")
        if args.route == "launceston" and ticket == "2 adults":
            ticket = "adult 2"
        tickets = {"family 1", "family 2"} if ticket == "family" else {ticket}
        skipped = []
        rows, notes = parse(fetch_text(url), args.route, skipped)
        candidates = destination_rows(rows, args.destination, skipped)
        matches = [r for r in candidates if ticket is None or plain(r["ticket"].rstrip("*")) in tickets]
        warning = WARNING
        if args.route == "peninsula":
            warning += " Senior card rules may conflict between rows and page notes. Eligibility unknown."
        child = [n for n in notes if n.startswith("Child tickets ")]
        if (ticket == "child" and candidates and not matches and not skipped and len(child) == 1
                and args.route in ("eastern", "launceston")):
            warning += " Child conditions only. No child price listed in the fare tables."
            matches = [dict(table="Fare information", ticket="Child", description=child[0],
                            heading=None, destinations=[], zone=None, one_way_aud=None, return_aud=None)]
        meta = provenance(url, "SkyBus", licence=LICENCE)
        meta.update(route=args.route, currency="AUD", effective_date=None, warning=warning, page_notes=notes,
                    total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if not matches:
            if skipped:
                return error_envelope(6, "Cannot verify a matching fare on an incomplete page", meta)
            return error_envelope(2, "No matching fare. Omit filters to list ticket and destination names.", meta)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, "SkyBus"), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, IndexError) as exc:
        code, message = 6, f"Cannot verify SkyBus fare tables: {exc}"
    return error_envelope(code, message, provenance(url, "SkyBus"))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(f"SkyBus | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{m['returned']} results | {m['total']} fare rows | AUD | {m['warning']}")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["table"], r["heading"] or m["route"], r["ticket"], r["description"], sep=" | ")
            if r["destinations"]:
                print("  Selector:", ", ".join(r["destinations"]))
            print("  One way", r["one_way_aud"] or "unlisted", "| Return", r["return_aud"] or "unlisted")
        for note in m["page_notes"]:
            if note not in [r["description"] for r in data["results"]]:
                print(note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
