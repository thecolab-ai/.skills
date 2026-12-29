#!/usr/bin/env python3
"""Read one annual AUTRA ultra and trail race calendar."""
import argparse
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.autra.asn.au"
BASE = "https://" + HOST
OWNER = "Australian Ultra & Trail Runners Association"
RIGHTS = "Copyright AUTRA. All rights reserved."
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
HEAD = ["Event start date*", "Event Name*", "Event distances/durations*", "IAU Label",
        "Venue", "Location state*", "AUTRA member discount*"]
NOTE = ("Published starts only. Calendar may include cancelled and past races. "
        "No update timestamp, start time, zone, safety or live status check. "
        "Keep all distance wording. Missing units unknown.")
HIDDEN = re.compile(r'<(?:s|strike|del)\b|\s(?:hidden\b|colspan\b|rowspan\b)|line-through|'
                    r'display\s*:\s*none|visibility\s*:\s*(?:collapse|hidden)', re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def same_page(url, other):
    requested, actual = urlsplit(url), urlsplit(other)
    return (actual.scheme == "https" and actual.hostname == HOST and actual.port in (None, 443)
            and actual.path.removesuffix("/") == requested.path.removesuffix("/")
            and not actual.query)


def canonical_matches(page, url):
    links = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    return len(links) == 1 and same_page(url, links[0])


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if not same_page(url, final):
        raise ValueError("Redirect changed the requested page or parameters")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def source(year):
    return f"{BASE}/upcoming-{year}"


def start_date(label, year):
    if re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/" + str(year), label):
        return datetime.strptime(label, "%d/%m/%Y").date(), False
    match = re.fullmatch(r"([0-9]{1,2})[ -]([A-Za-z]{3})(?:[ -]([0-9]{2}|[0-9]{4}))?", label)
    if not match or match[3] not in (None, str(year), str(year)[2:]):
        raise ValueError("unverified start date or different year")
    day = datetime.strptime(f"{match[1]} {match[2]} {year}", "%d %b %Y").date()
    return day, match[3] is None


def race(raw, year):
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
    if (len(cells) != len(HEAD) or raw.count("<td") != len(HEAD) or raw.count("</tr>") != 1
            or HIDDEN.search(raw) or "\ufffd" in html.unescape(raw)):
        raise ValueError("changed, hidden or damaged row")
    stamp, name, distances, _, venue, state, discount = map(text, cells)
    if not name or state not in STATES:
        raise ValueError("missing name or unrecognised state")
    day, year_from_calendar = start_date(stamp, year)
    warnings = []
    if year_from_calendar:
        warnings.append("start year from calendar heading only")
    if not distances:
        warnings.append("distance or duration unknown")
    if not venue:
        warnings.append("venue unknown")
    # Some href attributes are broken at apostrophes. Never reconstruct the slug.
    links = [re.findall(r'<a href="(/event/[A-Za-z0-9_ -]+)" class="cellLink">', c) for c in cells]
    url = None
    if len(links[0]) == 1 and all(v == links[0] for v in links):
        url = BASE + quote(links[0][0])
    else:
        warnings.append("event link missing, malformed or inconsistent")
    if re.search(r"cancel|postpon|\bTBC\b", " ".join((name, distances, venue)), re.I):
        warnings.append("check cancellation, postponement or tentative wording")
    return dict(name=name, start_date=day.isoformat(), printed_date=stamp, year_from_calendar=year_from_calendar,
                distances_or_durations=distances or None, state=state, venue=venue or None,
                member_discount_label=discount or None, url=url, warnings=warnings)


def parse(page, year):
    page = visible_html(page, prices=True)
    page = re.sub(r"<!--.*?-->|<(script|style|template|svg)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or "<!--" in page or not canonical_matches(page, source(year))
            or f">{year} EVENTS</" not in page or page.count("<table") != 1
            or re.search(r"""rel\s*=\s*['"]?next\b|pagination|load more|show more|[?&]page=""", page, re.I)):
        raise ValueError("incomplete, paginated or different calendar")
    table, = re.findall(r"<table\b.*?</table>", page, re.S)
    prefix, header, *blocks = re.split(r"(?=<tr\b)", table)
    if (table.count("</tr>") > len(blocks) + 1 or "</tbody>" not in table
            or not blocks
            or HIDDEN.search(prefix + header)
            or [text(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)] != HEAD):
        raise ValueError("changed or incomplete race table")
    rows, skipped = [], []
    for pos, raw in enumerate(blocks, 1):
        try:
            rows.append((pos, race(raw, year)))
        except ValueError as exc:
            fields = re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
            skipped.append(dict(row=pos, label=text(fields[1])[:120] if len(fields) > 1 else None, reason=str(exc)))
    urls = Counter(row["url"] for _, row in rows if row["url"])
    keys = Counter((r["start_date"], r["name"].casefold(), r["state"]) for _, r in rows)
    verified = []
    for pos, row in rows:
        key = row["start_date"], row["name"].casefold(), row["state"]
        if keys[key] > 1 or urls[row["url"]] > 1:
            skipped.append(dict(row=pos, label=row["name"], reason="duplicate race or event link"))
        else:
            verified.append(row)
    return verified, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", choices=(2026, 2027), type=int)
    parser.add_argument("--month", type=int, choices=range(1, 13), help="start month")
    parser.add_argument("--state", type=str.upper, choices=STATES)
    parser.add_argument("--name", help="part of event name")
    parser.add_argument("--json", action="store_true")
    url = source(2027)
    try:
        args = parser.parse_args(argv)
        url = source(args.year)
        term = plain(args.name)
        if args.name is not None and not term:
            raise Invalid("Enter a nonblank race name")
        page = fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=3000000)
        rows, skipped = parse(page, args.year)
        results = [r for r in rows if term in plain(r["name"])
                   and (not args.month or int(r["start_date"][5:7]) == args.month)
                   and (not args.state or args.state == r["state"])]
        meta = provenance(url, OWNER, licence=RIGHTS)
        meta.update(calendar_year=args.year, note=NOTE, total=len(rows) + len(skipped),
                    returned=len(results), skipped_count=len(skipped), skipped=skipped, paging_complete=True,
                    partial=bool(skipped or any(r["warnings"] for r in results)))
        # Only identify past starts when the date has passed even in WA (UTC+08).
        west = datetime.now(timezone(timedelta(hours=8))).date()
        meta["wa_date"] = west.isoformat()
        for row in results:
            row["start_before_wa_today"] = date.fromisoformat(row["start_date"]) < west
        if not results:
            if skipped:
                return error_envelope(6, "No verified match in incomplete calendar", meta)
            raise Invalid("No matching start in the published calendar")
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify AUTRA calendar ({exc})", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "calendar entries.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            start = r["start_date"]
            if r["year_from_calendar"]:
                start += f" (printed {r['printed_date']})"
            print(start, "(past start)" if r["start_before_wa_today"] else "", r["state"], r["name"])
            print(r["distances_or_durations"] or "distance unknown", r["venue"] or "venue unknown",
                  r["url"] or "link unknown", sep=" | ")
            if r["member_discount_label"]:
                print("AUTRA member discount as printed", r["member_discount_label"])
            if r["warnings"]:
                print(*r["warnings"], sep=". ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
