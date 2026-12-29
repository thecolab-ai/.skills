#!/usr/bin/env python3
"""Read NSW State forest notices as listed by Forestry Corporation."""
import argparse
import html
import unicodedata
from datetime import datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE = "https://forestclosure.fcnsw.net/"
URL = BASE + "indexframe"
GUIDE = "https://www.forestrycorporation.com.au/visiting/closures"
OWNER = "Forestry Corporation of NSW"
NOTICE = "© State of New South Wales through Forestry Corporation"
SCOPE = ("Listed notices only. Index update time and present access unknown. Dates may conflict "
         "with notice text. Check the linked notice and map for the specific area. "
         "Statewide notices and separate fire bans are outside this list.")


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


def one(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated notice field")
    return values[0].strip()


def visible_text(value):
    return " ".join(unescape(value).split())


def local_date(value):
    # The source supplies .NET UTC timestamps but displays calendar dates.
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[.]\d{7}Z", value):
        raise ValueError("Unexpected notice timestamp")
    stamp = datetime.fromisoformat(value[:-2] + "+00:00")
    try:
        return stamp.astimezone(ZoneInfo("Australia/Sydney")).date()
    except OverflowError as exc:
        raise ValueError("Notice date outside local calendar range") from exc


def dates(body, today):
    values = re.findall(r'<time format="dddd, d MMM yyyy">([^<]+)</time>', body)
    if len(values) != 2 or body.count("<time") != 2 or "until" not in body:
        raise ValueError("Expected start and end dates")
    start = local_date(values[0])
    end = None if values[1] == "further notice" else local_date(values[1])
    if end and end < start:
        raise ValueError("Reversed notice dates")
    timing = "end date passed" if end and end < today else (
        "future start date" if start > today else "no fixed end date" if not end else "within listed dates")
    return dict(start=start.isoformat(), until=end.isoformat() if end else values[1],
                source_start=values[0], source_until=values[1], date_context=timing)


def visible_markup(page):
    return re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)


def parse_index(page, today, skipped=None):
    visible = visible_markup(page)
    panel = one(r'id="closuresList"[^>]*>(.*?)</ol>\s*</div>', visible)
    heading, section = panel.split("<ol>")
    if not heading.strip().endswith("<h2>Forest notices in selected area</h2>"):
        raise ValueError("Missing or changed forest notice heading")
    cards = re.findall(r'<li id="closureItem(\d+)">(.*?)</li>', section, re.S)
    count = len(cards)
    if (not count or section.count("<li") != count or page.count("ClosureDetailsFrame?id=") != count
            or page.count("closureLayers.push(") != count
            or re.search(r'pagination|rel\s*=\s*["\x27]next|[?&]page=|load more', page, re.I)):
        raise ValueError("Incomplete or paginated forest notice list")
    result, seen = {}, set()
    for expected, (position, card) in enumerate(cards):
        if expected != int(position):
            raise ValueError("Inconsistent notice position")
        number = None
        title = ""
        try:
            number = one(r'href="[.]/ClosureDetailsFrame\?id=([0-9]+)"', card)
            title = visible_text(one(r'title="([^"]+)"', card))
            if not title or title != visible_text(one(r"<h3>([^<]+)</h3>", card)):
                raise ValueError("Missing or inconsistent notice title")
            period = dates(card, today)
        except ValueError as exc:
            if skipped is None:
                raise
            if not title:
                heading = re.search(r"<h3>([^<]+)</h3>", card)
                title = visible_text(heading[1]) if heading else ""
            skipped.append(dict(id=number, title=title or f"Entry {expected + 1}", reason=str(exc)))
            period = None
        if number in seen:
            raise ValueError("Repeated notice ID")
        if number is not None:
            seen.add(number)
        if period is None:
            continue
        result[number] = dict(id=number, title=title, url=BASE + "ClosureDetailsFrame?id=" + number,
                              **period)
    return result


def detail(page, row, today, documents=None):
    main = one(r"<main\b[^>]*>(.*?)</main>", page)
    title = visible_text(one(r"<h2>([^<]+)</h2>", main))
    when = one(r"<h3>When</h3>(.*?)<h3>More Information</h3>", main)
    if title != row["title"] or any(row[k] != v for k, v in dates(when, today).items()):
        raise ValueError("Notice no longer matches index")
    section = one(r"<h3>More Information</h3>(.*?)<h3>Location</h3>", main)
    # Return only visible document names. Download URLs may be temporary.
    information, _, attachments = section.partition("<h3>Documents</h3>")
    if documents is not None:
        for anchor in re.findall(r"<a\b[^>]*>(.*?)</a>", visible_markup(attachments), re.I | re.S):
            label = visible_text(re.sub("<[^>]+>", "", anchor))
            if label:
                documents.append(label)
    body = one(r'<div class="text-container-wd">(.*?)</div>\s*</p>\s*$', information)
    if re.search(r"<(script|style|iframe|form)\b", body, re.I):
        raise ValueError("Unexpected embedded content")
    blocks = re.split(r"</?(?:p|br|div|li|tr|th|td|h[1-6])\b[^>]*>", body, flags=re.I)
    lines = [visible_text(re.sub("<[^>]+>", "", part)) for part in blocks]
    if not any(lines):
        raise ValueError("Missing notice text")
    return [line for line in lines if line]


def check_url(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    query = parse_qs(actual.query, keep_blank_values=True, strict_parsing=True)
    if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or query != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or search")


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"forestclosure.fcnsw.net"},
                                        timeout=15, max_bytes=4_000_000)
    text = data.decode("utf-8-sig")
    check_url(url, final)
    if "</html>" not in text or "\ufffd" in text:
        raise ValueError("Redirected or incomplete page")
    return text


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--match", help="substring of the notice title")
    mode.add_argument("--detail", help="number from a listed notice")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=NOTICE + ". Restricted reuse.")
    meta.update(source_page=GUIDE, timezone="Australia/Sydney", scope=SCOPE)
    try:
        args = parser.parse_args(argv)
        if args.match is not None and not plain(args.match):
            raise InputError("Supply part of a notice title")
        if args.detail is not None and not re.fullmatch("[0-9]+", args.detail):
            raise InputError("Supply a listed notice number")
        index = fetch(URL)
        now = datetime.now(timezone.utc)
        today = now.astimezone(ZoneInfo("Australia/Sydney")).date()
        meta.update(retrieved_at=now.isoformat().replace("+00:00", "Z"), local_date=today.isoformat())
        skipped = []
        listing = parse_index(index, today, skipped)
        term = plain(args.match)
        matches = [r for r in listing.values() if (not args.detail or args.detail == r["id"])
                   and term in plain(r["title"])]
        meta.update(total_listed=len(listing) + len(skipped), matched=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if not matches and skipped:
            raise ValueError("No verified match in partial index. Notice and access unknown.")
        if not matches:
            raise InputError("No matching listed notice. Access unknown.")
        if args.detail and matches:
            row = matches[0]
            meta["detail_url"] = row["url"]
            row["documents"] = []
            row["information"] = detail(fetch(row["url"]), row, today, row["documents"])
            meta["detail_retrieved_at"] = provenance(row["url"], OWNER)["retrieved_at"]
        payload = result_envelope(matches, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Australia/Sydney time zone data required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        payload = error_envelope(6, f"Cannot verify forest notices: {exc}", meta)
    if "--json" not in argv and meta.get("partial"):
        print("Partial index. Skipped", meta["skipped_count"], "unverified notices:",
              file=sys.stderr if "error" in payload else sys.stdout)
        for item in meta["skipped"]:
            print("  {id} {title} ({reason})".format(**item), file=sys.stderr if "error" in payload else sys.stdout)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{NOTICE} · {GUIDE}\n{URL} · retrieved {meta['retrieved_at']}")
        print(f"{len(matches)} of {meta['total_listed']} notices · NSW dates as of {today}\n{meta['scope']}")
        for row in matches:
            print(f"{row['id']}  {row['title']}\n  {row['start']} until {row['until']} "
                  f"({row['date_context']})\n  {row['url']}")
            if "information" in row:
                print(f"  Detail retrieved {meta['detail_retrieved_at']}")
                print(*row["information"], sep="\n")
                for name in row["documents"]:
                    print("  Document listed:", name)
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
