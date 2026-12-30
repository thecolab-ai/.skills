#!/usr/bin/env python3
"""Read Marbecks New Zealand releases and upcoming editions."""
import argparse
from collections import Counter
import unicodedata
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime
from provenance import error_envelope, provenance, result_envelope

HOST = "www.marbecks.co.nz"
BASE = "https://" + HOST
ROOT = BASE + "/cd/nz/"
HEADINGS = {"new": "New", "upcoming": "Upcoming"}
SIZE = 20
MAX_PAGES = 10


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final != url:
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8", errors="replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def single(pattern, raw):
    match, = re.findall(pattern, raw, re.S)
    return match


def edition(row, section, today):
    if "\ufffd" in row:
        raise ValueError("damaged edition")
    prices = re.sub(r"<(s|del|strike)\b[^>]*>.*?</\1>", "", row, flags=re.I | re.S)
    price = single(r'<span class="price">\$([0-9]+\.[0-9]{2})</span>', prices)
    stock = clean(single(r'<span class="stock">(.*?)</div>', row))
    details = single(r'<div class="details">(.*?)</div>', row)
    path, code = single(r'<a href="(/detail/([0-9]+)/[A-Za-z0-9-]+)">', details)
    credits = [(k, clean(v)) for k, v in re.findall(r'<span class="(\w+)">(.*?)</span>',
                                                   single(r"<a [^>]+>(.*?)</a>", details), re.S)]
    roles = [k for k, _ in credits]
    if (roles not in (["artistname", "albumtitle"], ["composer", "title", "performer"])
            or not all(v for _, v in credits) or not stock or price == "0.00"):
        raise ValueError("unverified credit, price or availability")
    fields = dict(credits)
    info = clean(single(r'<span class="description">(.*?)</span>', details))
    # Multiple labels can precede the final format separator.
    label, medium, kind, day = single(r"^\[ ([^\]]+) / ([^\]]+) - (released|due) (\d{1,2}/[A-Za-z]{3}/\d{4}) \]", info)
    date = datetime.strptime(day, "%d/%b/%Y").date()
    age = (today - date).days
    if ((section == "new" and (kind != "released" or age < 0))
            or (section == "upcoming" and kind != "due")):
        raise ValueError("date outside the selected release window")
    return dict(catalogue_id=code, title=credits[1][1], artist=fields.get("artistname"),
                composer=fields.get("composer"), performer=fields.get("performer"),
                label=label, format=medium, date_type=kind, release_date=date.isoformat(),
                price_nzd=price, availability=stock, url=BASE + path)


def page_rows(page, section, number, today):
    visible = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    title = clean(single(r"<title>(.*?)</title>", visible))
    if (title != f"Marbecks » New Zealand {HEADINGS[section]} Releases » Page {number}"
            or "</html>" not in visible):
        raise ValueError("incomplete or unexpected release page")
    if section == "upcoming" and number == 1 and '<section class="intro">' in visible:
        notice = re.findall(r'<section class="intro">\s*<p>(.*?)</p>', visible, re.S)
        if [clean(p) for p in notice] == [
                "I’m sorry, there are no New Zealand titles due for release / re-release in the near future."]:
            if ('<h1>New Zealand Upcoming Releases</h1>' not in visible
                    or re.search(r"""Displaying items|<tbody|class="details"|/detail/|\brel\s*=\s*['"]?next\b|unavailable|unable to load""",
                                 visible, re.I)):
                raise ValueError("Conflicting release notice")
            return 0, []
    start, end, total = map(int, single(r"Displaying items (\d+) to (\d+) of (\d+)", clean(visible)))
    if end == total and re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b""", visible, re.I):
        raise ValueError("Unexpected next page after final release")
    body = single(r"<tbody>(.*?)</tbody>", visible)
    prefix, *rows = re.split(r"<tr\b[^>]*>", body)
    if (prefix.strip() or not rows
            or start != (number - 1) * SIZE + 1 or end != min(total, number * SIZE)
            or len(rows) != end - start + 1 or total > SIZE * MAX_PAGES):
        raise ValueError("missing editions, overlapping pages or list exceeds page limit")
    items = []
    for pos, row in enumerate(rows, start):
        try:
            content = single(r"^(.*?)</tr>\s*$", row)
            items.append(edition(content, section, today))
        except ValueError:
            # A broken price or credit can still leave an identifiable duplicate.
            codes = set(re.findall(r'href="/detail/(\d+)/', row))
            code = codes.pop() if len(codes) == 1 else None
            items.append(dict(catalogue_id=code, skipped=f"item {pos} (catalogue {code or 'unknown'})"))
    return total, items


def matches_query(row, query):
    fields = [plain(row[key]) for key in ("title", "artist", "composer", "performer", "format")]
    if any(query in field for field in fields):
        return True
    # A combined artist, title and format query must describe one edition.
    words = set(re.findall(r"\w+", query))
    return bool(words) and words <= set(re.findall(r"\w+", " ".join(fields)))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=HEADINGS)
    parser.add_argument("--search", help="title, credit or format, including combined keywords")
    parser.add_argument("--json", action="store_true")
    source = ROOT + "new/"

    def meta():
        return provenance(source, "Marbecks", licence="Copyright Marbecks. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        source = ROOT + args.section + "/"
        query = plain(args.search)
        if args.search is not None and not query:
            raise InputError("Supply non-blank search text")
        today = nztime.now().date()
        rows = []
        expected = None
        for number in range(1, MAX_PAGES + 1):
            url = source + str(number) + "/"
            page = fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=500_000)
            total, items = page_rows(page, args.section, number, today)
            if expected is not None and total != expected:
                raise ValueError("catalogue changed during retrieval")
            expected = total
            rows.extend(items)
            if len(rows) == total:
                break
        if len(rows) != expected:
            raise ValueError("missing release page")
        counts = Counter(r["catalogue_id"] for r in rows if r["catalogue_id"])
        skipped, matches = [], []
        for pos, row in enumerate(rows, 1):
            if "skipped" in row:
                skipped.append(row["skipped"])
            elif counts[row["catalogue_id"]] > 1:
                skipped.append(f"item {pos} (duplicate catalogue {row['catalogue_id']})")
            elif matches_query(row, query):
                matches.append(row)
        if skipped and not matches:
            raise ValueError("No verifiable match in partial list: " + ", ".join(skipped))
        if rows and not matches:
            raise InputError("No matching title, credit or format in this NZ release list")
        info = dict(meta(), total=expected, returned=len(matches), pages=number,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, timezone="Pacific/Auckland", stock_updated_at=None,
                    note="NZ releases only. Dates are NZ local. Stock update time unknown. "
                         "ETAs and pre-orders do not guarantee availability or delivery.")
        if not rows:
            info["note"] += " No releases listed. Stock unknown."
        limit = 120 if args.section == "new" else 0
        if any((today - datetime.fromisoformat(r["release_date"]).date()).days > limit for r in matches):
            info["note"] += " Some release dates are over 120 days old or due dates have passed."
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Marbecks listing ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["returned"], "of", info["total"], "across", info["pages"], "pages.", info["note"])
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
        for row in data["results"]:
            credit = row["artist"] or f'{row["composer"]} / {row["performer"]}'
            print(credit, "•", row["title"], "•", row["label"], "•", row["format"])
            print(" ", row["date_type"], row["release_date"], "• NZD", row["price_nzd"], "•", row["availability"])
            print(" ", row["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
