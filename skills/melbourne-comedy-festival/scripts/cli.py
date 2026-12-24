#!/usr/bin/env python3
"""Read Melbourne International Comedy Festival gift voucher listings and public show details."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, date
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Melbourne International Comedy Festival"
HOST = "www.comedyfestival.com.au"
BASE = f"https://{HOST}"
URL = BASE + "/all-the-shows-to-choose-from/"
ZONE = "Australia/Melbourne"
NOTICE = ("Festival gift voucher directory only. Excludes purchases through external ticket sellers. "
          "Times are Melbourne local including daylight saving. Prices in AUD are show-wide. "
          "Fees, discounts and entry conditions vary. Check the linked show for changes. "
          "Publication date, ticket availability and voucher validity unknown.")
HIDDEN = re.compile(r"""<(?:strike|s|del|template|script|style)\b|\shidden\b|line-through|display\s*:\s*none"""
                    r"""|visibility\s*:\s*(?:collapse|hidden)|aria-hidden\s*=\s*['"]?true|\ufffd""", re.I)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def one(pattern, text):
    item, = re.findall(pattern, text, re.S)
    return item


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=4500000, same_page=True)
    if "</html>" not in page or re.search(">Load more<", page, re.I):
        raise ValueError("Incomplete or paged listing")
    empty_page.no_next_page(page)
    return re.sub(r"<!--.*?-->", "", page, flags=re.S)


def session(block, slug, year, now):
    if HIDDEN.search(block):
        raise ValueError
    sid, day, time = one(
        r'^<a href="/browse-shows/' + slug + r'/\?session=([1-9]\d*)" '
        r'class="special-offers__session button" data-sessionID="\1">\s*'
        r'<strong>(\d+ \w+)</strong>\s*<span class="special-offers__session-time">'
        r'(\d+\.\d\d[AP]M)</span>\s*</a>$', block)
    start = datetime.strptime(f"{day} {year} {time}", "%d %b %Y %I.%M%p").replace(tzinfo=now.tzinfo)
    if start.utcoffset() != start.replace(fold=1).utcoffset():
        raise ValueError
    return dict(session_id=int(sid), start=start.isoformat(timespec="minutes"),
                date_passed=start.date() < now.date())


class Visibility(HTMLParser):
    """Track withdrawn ancestors without treating collapsed festival panels as withdrawn."""

    def __init__(self, fragment):
        super().__init__()
        self.stack = []
        self.links = []
        self.venues = []
        self.feed(fragment)
        self.close()

    def handle_starttag(self, tag, attrs):
        raw = self.get_starttag_text()
        if dict(attrs).get("class") in ("special-offers__accordion__content", "accordion__content"):
            raw = raw.replace(' aria-hidden="true"', "")
        hidden = bool(HIDDEN.search(raw) or (self.stack and self.stack[-1][1]))
        if tag == "a":
            self.links.append(hidden)
        if tag == "span" and dict(attrs).get("class") == "venue":
            self.venues.append(hidden)
        if tag not in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
                        "param", "source", "track", "wbr"):
            self.stack.append((tag, hidden))

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def show(card, year, now, skipped):
    head, *links = re.split(r"(?=<a\b)", card)
    image, details, *slots = links
    prefix = head + image + details.split("</button>")[0]
    hidden = Visibility(card).links[2:]
    if HIDDEN.search(prefix) or "View Available Dates" not in prefix or not slots or len(hidden) != len(slots):
        raise ValueError
    slug = one(r'href="/browse-shows/([a-z0-9-]+)/" class="show-block__details"', details)
    path = "/browse-shows/" + slug + "/"
    if one(r'href="([^"]+)"', image) != path:
        raise ValueError
    name = clean(one(r"<h3>(.*?)</h3>", details))
    act = clean(one(r"<h4>(.*?)</h4>", details))
    if not name:
        raise ValueError
    sessions = []
    for pos, part in enumerate(slots, 1):
        try:
            if hidden[pos-1]:
                raise ValueError
            sessions.append(session(one(r"^(.*?</a>)", part), slug, year, now))
        except ValueError:
            skipped.append(f"{slug} session {pos}")
    return dict(show=slug, title=name, act=act or None, url=BASE + path, sessions=sessions)


def directory(page, now, meta):
    main = one(r'<main class="main">(.*?)</main>', page)
    intro, body = main.split('<section class="special-offers">')
    year = int(one(r"Shows for the (20\d\d) Festival", intro))
    if year > now.year + 1:
        raise ValueError("Unexpected festival year")
    if year < now.year:
        meta["notice"] += f" Past festival year {year}."
    terms = clean(one(r"<p>(Gift Vouchers are only valid for shows.*?)</p>", intro))
    if ("external ticketing provider" not in terms or "Gift Vouchers can be redeemed for" not in intro
            or set(re.findall(r"(20\d\d) Festival", intro)) != {str(year)}):
        raise ValueError("Changed voucher scope or year")
    blocks = re.split(r'(?=<div\b[^>]*class="special-offers__show\b)', body)[1:]
    total = len(re.findall(r"<a\b", body)) - 2*len(blocks)
    if (len(blocks) != body.count("show-block__thumbnail") or body.count("</section>") != 1
            or (blocks and total <= 0) or (not blocks and body.strip() != "</section>")
            or max(body.count("?session="), body.count("data-sessionID="),
                   body.count("special-offers__session-time")) > total):
        raise ValueError("Changed show or session structure")
    if not blocks:
        empty_page.check(page)
    rows, skipped = [], []
    for pos, card in enumerate(blocks, 1):
        try:
            row = show(card, year, now, skipped)
            rows.append(row)
        except ValueError:
            skipped.append(f"Show {pos}: {clean(card)[:80]}")
    ids = Counter(s["session_id"] for r in rows for s in r["sessions"])
    slugs = Counter(r["show"] for r in rows)
    valid = []
    for row in rows:
        key = row["show"]
        if slugs[key] != 1:
            skipped.append("Duplicate show " + key)
            continue
        slots = []
        for slot in row["sessions"]:
            if ids[slot["session_id"]] != 1:
                skipped.append(f"{key} duplicate session {slot['session_id']}")
            else:
                slots.append(slot)
        if slots:
            row["sessions"] = slots
            valid.append(row)
    if blocks and not valid:
        raise ValueError("No verifiable shows")
    lost = total - sum(len(r["sessions"]) for r in valid)
    if lost < 0 or (lost and not skipped):
        raise ValueError("Session count mismatch")
    meta.update(latest_data=str(year), voucher_terms=terms, total_shows=len(blocks), total_sessions=total,
                skipped_shows=len(blocks)-len(valid), skipped_sessions=lost, skipped=skipped,
                partial=bool(skipped), paging_complete=True)
    return valid


def details(page, row, meta):
    title = " | ".join(x for x in (row["act"], row["title"], OWNER) if x)
    if clean(one(r"<title>(.*?)</title>", page)) != title:
        raise ValueError("Show title mismatch")
    first = page.split("<h3><span>Ticket Prices", 1)[0].rsplit("Show Details</h2>", 1)[-1]
    if HIDDEN.search(first):
        raise ValueError("Hidden show details")
    panels = re.split(r"<h3><span>(?:Ticket Prices|Time|Venue)</span></h3>", page, maxsplit=3)
    if re.findall(r"<h3><span>(Ticket Prices|Time|Venue)</span></h3>", page)[:3] != ["Ticket Prices", "Time", "Venue"]:
        raise ValueError("Missing or reordered details")
    _, price, times, venue = panels
    labels = re.findall(r'(<span\b[^>]*class="venue"[^>]*>.*?</span>)', venue, re.S)
    if (not labels or Visibility(venue).venues != [False] * len(labels)
            or any(HIDDEN.search(label) or not clean(label) for label in labels)):
        raise ValueError("Missing or hidden venue labels")
    row["venue_labels"] = [clean(label) for label in labels]
    for part in (price, times):
        if HIDDEN.search(part.replace('class="accordion__content" role="region" aria-hidden="true"', "")):
            raise ValueError("Unverified price or venue")
    row["ticket_prices"] = clean(price)
    row["venue_schedule"] = [clean(block) for block in re.findall(r"<div>\s*((?:<span[^>]*></span>\s*)*"
                                                                  r"<strong>.*?)</div>", times, re.S)]
    if (not re.search(r"\$[0-9]|\bfree\b", row["ticket_prices"], re.I) or not row["venue_schedule"]
            or times.count("<strong>") != len(row["venue_schedule"])):
        raise ValueError("Incomplete prices or venue schedule")
    raw = json.loads(one(r"window\.sessionData = (\[.*?\]);", page))
    if not isinstance(raw, list):
        raise ValueError("Missing session data")
    records = {}
    for entry in raw:
        if isinstance(entry, dict) and type(entry.get("sessionId")) is int:
            records.setdefault(entry["sessionId"], []).append(entry)
    verified = []
    for slot in row["sessions"]:
        sid = slot["session_id"]
        try:
            source, = records.get(sid, [])
            start = datetime.fromisoformat(slot["start"])
            if (source.get("hidden") is not False or source.get("date") != start.date().isoformat()
                    or source.get("fullDate") != start.strftime("%Y-%m-%dT%H:%M:%S")
                    or source.get("time") != start.strftime("%I:%M %p").lstrip("0")
                    or not isinstance(source.get("status"), str) or not source["status"].strip()
                    or any(type(source.get(key)) is not bool for key in ("cancelled", "soldout"))):
                raise ValueError
            slot.update(listing_label=source["status"], cancelled=source["cancelled"], sold_out=source["soldout"])
            verified.append(slot)
        except ValueError:
            meta["partial"] = True
            meta["skipped_sessions"] += 1
            meta["skipped"].append(f"Unverified detail session {sid}")
    row["sessions"] = verified
    if not verified:
        raise ValueError("No matching verified detail sessions")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Part of the show or performer name")
    parser.add_argument("--date", help="Melbourne date YYYY-MM-DD")
    parser.add_argument("--show", help="Directory slug, adds show-wide prices and venue schedule")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="Copyright MICF and licensors")
    try:
        args = parser.parse_args(argv)
        if args.date is not None and date.fromisoformat(args.date).isoformat() != args.date:
            raise ValueError("Use YYYY-MM-DD")
        query = plain(args.search)
        if args.search is not None and not query:
            raise ValueError("Enter a non-empty search")
        if args.show is not None and not re.fullmatch("[a-z0-9-]+", args.show):
            raise ValueError("Use a listed show slug")
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    meta.update(notice=NOTICE, timezone=ZONE)
    try:
        now = datetime.now(ZoneInfo(ZONE))
        matches = []
        for row in directory(fetch(URL), now, meta):
            if (args.show and args.show != row["show"]) or not any(
                    query in plain(row[k]) for k in ("act", "title")):
                continue
            if args.date:
                row["sessions"] = [s for s in row["sessions"] if s["start"][:10] == args.date]
            if row["sessions"]:
                matches.append(row)
        if not meta["total_shows"]:
            meta["notice"] += " The source lists no voucher shows for this festival year."
        elif not matches:
            if meta["skipped"]:
                raise ValueError("no verified listing matches, but skipped entries could")
            return error_envelope(2, "No voucher listing matches.", meta)
        if args.show and matches:
            meta["detail_url"] = matches[0]["url"]
            details(fetch(meta["detail_url"]), matches[0], meta)
        meta.update(returned_shows=len(matches), returned_sessions=sum(len(r["sessions"]) for r in matches))
        return result_envelope(matches, meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify festival listing: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print("{returned_shows}/{total_shows} shows, {returned_sessions}/{total_sessions} sessions.".format(**m))
        print(m["notice"], m["voucher_terms"], sep="\n")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_shows"], "shows and", m["skipped_sessions"], "sessions", *m["skipped"])
        for row in data["results"]:
            print(row["title"], row["act"] or "", row["show"], row["url"])
            if "ticket_prices" in row:
                print(row["ticket_prices"], *row["venue_labels"], *row["venue_schedule"], sep="\n")
            for slot in row["sessions"]:
                print(slot["start"], "date passed" if slot["date_passed"] else "", slot.get("listing_label", ""),
                      "cancelled" if slot.get("cancelled") else "", "sold out" if slot.get("sold_out") else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
