#!/usr/bin/env python3
"""Read one council's published property rates instalment dates for the current rating year."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

SOURCES = {
    "hamilton": ("Hamilton City Council", "https://hamilton.govt.nz/property-rates-and-building/rates/understandrates"),
    "upper-hutt": ("Upper Hutt City Council", "https://www.upperhutt.govt.nz/council/Rates/How-and-when-to-pay"),
    "tasman": ("Tasman District Council", "https://www.tasman.govt.nz/my-property/rates/rates-due-dates-and-penalties"),
}
NOTE = ("Pacific/Auckland calendar dates for ordinary property rates. "
        "Check the individual invoice. Payment cutoff times, penalties and water charges excluded.")
WORDS = ("One", "Two", "Three", "Four")
NUMBERS = (1, 2, 3, 4)
HIDDEN = r"<(?:del|s|strike|template)\b|\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden|line-through"

NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s>]))""", re.I)


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def visible(raw):
    if re.search(HIDDEN, raw, re.I) or "\ufffd" in clean(raw):
        raise ValueError("unreadable schedule")


def one(pattern, source):
    hits = re.findall(pattern, source, re.S)
    if len(hits) != 1:
        raise ValueError("missing or ambiguous schedule")
    return hits[0]


def rows_of(block):
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", block, re.S)
    if len(rows) != block.count("<tr") or len(rows) != block.count("</tr>") or not rows:
        raise ValueError("incomplete table")
    visible(re.sub(r"<tr\b[^>]*>.*?</tr>", "", block, flags=re.S))
    return rows


def cells(row, tag="td"):
    if re.search("colspan|rowspan", row, re.I):
        raise ValueError("merged columns")
    parts = re.findall(rf"<{tag}\b[^>]*>.*?</{tag}>", row, re.S)
    if not parts or len(parts) != row.count("<" + tag) or len(parts) != row.count("</" + tag + ">"):
        raise ValueError("incomplete cells")
    return parts


def read_hamilton(page, year, today):
    stamp = one(r"<p>Last updated <span>([^<>]+)</span></p>", page)
    modified = datetime.strptime(stamp, "%d %B %Y").date()
    if modified > today:
        raise ValueError("future page update")
    block = one(r"When are my rates due\?</a>(.*?)<div class=\"panel\">", page)
    visible(re.sub(r"<p\b.*?</p>", "", block, flags=re.S))
    period = f"{year}/{(year+1) % 100:02d}"
    items = re.findall(r"<p\b[^>]*>.*?</p>", block, re.S)
    if len(items) != block.count("</p>") or len(items) != len(re.findall(r"<p\b", block)):
        raise ValueError("incomplete date list")
    result = []
    for item in items:
        match = re.fullmatch(r"(\d{4}/\d\d) Instalment ([1-4]) (.+)", clean(item))
        if not match:
            continue
        # A stale line cannot supply a current date, even if its date looks plausible.
        result.append((int(match[2]), match[3] if match[1] == period else "", None, item))
    if len(items) > 4 or (len(items) != len(result) and len(items) < 4):
        raise ValueError("unexpected date list")
    return result, modified.isoformat()


def read_upper_hutt(page, year, today):
    intro = f"The current rating year starts on 1 July {year} and will end on 30 June {year+1}."
    block = one(re.escape(intro) + r"(.*?</table>)", page)
    header, *rows = rows_of(block)
    visible(header)
    if list(map(clean, cells(header, "th"))) != ["Instalment", "Invoice sent", "Invoice due"]:
        raise ValueError("changed invoice columns")
    if len(rows) > 4:
        raise ValueError("unexpected invoice rows")
    result = []
    for row in rows:
        try:
            number, month, due = map(clean, cells(row))
        except ValueError:
            continue
        if number in WORDS:
            result.append((WORDS.index(number) + 1, due, month, row))
    return result, None


def tasman_updated(page, today):
    # The time element's datetime attribute is "1". Missing or unreadable
    # display metadata need not invalidate the independently dated table.
    labels = re.sub(r"<(s|del|strike)\b.*?</\1>", "", page, flags=re.S | re.I)
    if labels.count("Last modified:") > 1:
        raise ValueError("ambiguous page update")
    stamp = re.search(r'Last modified:\s*<time\b[^>]*>([^<]+)</time>', labels)
    if not stamp or re.search(HIDDEN, stamp[0], re.I):
        return None
    try:
        date = datetime.strptime(stamp[1].strip(), "%d %b %Y, %H:%M").date()
    except ValueError:
        return None
    if date > today:
        raise ValueError("future page update")
    return date.isoformat()


def read_tasman(page, year, today):
    # The next table has the same headings but lists penalty dates.
    block = one(r"When are rates due\?</h2>(.*?)<h2>", page)
    intro, table = block.split("<table")
    visible(intro)
    if clean(intro) != f"The {year}/{year+1} rates instalments due dates are:" or table.count("</table>") != 1:
        raise ValueError("wrong or unclear rating year")
    header, data = rows_of("<table" + table)
    visible(header)
    visible(re.sub(r"<td\b.*?</td>", "", data, flags=re.S))
    if list(map(clean, cells(header))) != [f"Instalment {n}" for n in NUMBERS]:
        raise ValueError("changed instalment columns")
    dates = cells(data)
    if len(dates) != len(NUMBERS):
        raise ValueError("cannot align dates to instalments")
    return [(n, clean(cell), None, cell) for n, cell in zip(NUMBERS, dates)], tasman_updated(page, today)


def parse(page, council, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    if (not page.rstrip().endswith("</html>") or "<!--" in page
            or one(r'<link rel="canonical" href="([^"]+)"', page).removesuffix("/") != SOURCES[council][1]
            or NEXT_LINK.search(page)):
        raise ValueError("unexpected, paged or truncated council page")
    year = today.year if today.month >= 7 else today.year - 1
    reader = {"hamilton": read_hamilton, "upper-hutt": read_upper_hutt, "tasman": read_tasman}[council]
    entries, updated = reader(page, year, today)
    rows, skipped = [], []
    for n in NUMBERS:
        matches = [entry for entry in entries if entry[0] == n]
        if len(matches) != 1:
            skipped.append(f"Instalment {n} missing, unreadable or repeated")
            continue
        _, raw, month, markup = matches[0]
        try:
            visible(markup)
            due = datetime.strptime(raw, "%d %B %Y").date()
            # These councils bill once per July–June quarter.
            if due.year != year + (n > 2) or (due.month - 7) % 12 // 3 != n - 1:
                raise ValueError("date outside quarter")
            if month is not None:
                sent = datetime.strptime(month, "%B").month
                if (sent - 7) % 12 // 3 != n - 1 or sent > due.month:
                    raise ValueError("invoice month outside quarter")
        except ValueError:
            skipped.append(f"Instalment {n} unreadable or outside expected quarter")
            continue
        item = dict(instalment=n, due_date=due.isoformat())
        if month:
            item["invoice_sent_month"] = month
        rows.append(item)
    if not rows:
        raise ValueError("no verified dates for current rating year")
    return f"{year}/{year+1}", updated, rows, skipped


def normalise(value):
    name = plain(value)
    for key, (owner, _) in SOURCES.items():
        full = plain(owner)
        district = full.removesuffix(" council")
        if name in (full, district, district.removesuffix(" city").removesuffix(" district")):
            return key
    return name.replace(" ", "-")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=normalise)
    owner, url = SOURCES["hamilton"]
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        body, _, final = nzfetch.fetch_bytes(
            url, allowed_hosts={urlsplit(url).hostname}, timeout=18, max_bytes=1_000_000, expect_json=False)
        expected, actual = urlsplit(url), urlsplit(final)
        if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
                or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
            raise ValueError("Redirect changed the source page")
        page = body.decode("utf-8")
        period, updated, rows, skipped = parse(page, args.council, datetime.now(NZ).date())
        meta = provenance(url, owner, licence=f"© {owner}. Check council reuse terms.", latest_data=period)
        meta.update(page_updated=updated, timezone="Pacific/Auckland", warning=NOTE,
                    total=len(NUMBERS), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.UnexpectedReply:
        return error_envelope(6, "Unexpected council response", provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify rates schedule: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["licence"], meta["source_url"], "retrieved", meta["retrieved_at"])
        print(meta["latest_data"], meta["returned"], "of", meta["total"], "instalments, one page")
        if meta["page_updated"]:
            print("Page updated", meta["page_updated"])
        print(NOTE)
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep="\n")
        for r in data["results"]:
            print("Instalment", r["instalment"], "due", r["due_date"],
                  "invoice sent " + r["invoice_sent_month"] if "invoice_sent_month" in r else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
