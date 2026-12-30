#!/usr/bin/env python3
"""Read SafeWork NSW prosecution summaries in publication order on the page."""
import unicodedata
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
import nzfetch

HOST = "www.safework.nsw.gov.au"
URL = f"https://{HOST}/compliance-and-prosecutions/prosecutions"
CREDIT = "CC BY 4.0 with exclusions. © State of New South Wales (SafeWork NSW). For current information go to safework.nsw.gov.au."
NOTE = ("Published convictions only. Spent penalties excluded. Heading dates may differ from dates "
        "in the summary. Keep all parties, dates and outcomes together.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def read_page(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def visible_text(fragment):
    text = re.sub(r"<br\s*/?>", " ", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def conjunctions(text):
    # Only expand a conjunction between two parts of a phrase.
    return re.sub(r"(?<=\S)\s*&\s*(?=\S)", " and ", text)


def matches(row, term):
    fields = [row["heading"], *row["paragraphs"]]
    # A full calendar date may appear only in h3. Don't match 5 inside 25.
    day = re.fullmatch(r"(0?[1-9]|[12]\d|3[01]) ([a-z]+ \d{4})", term)
    if day:
        stamp = date.fromisoformat(row["heading_date"])
        fields.append(stamp.strftime("%d %B %Y"))
        number = int(day[1])
        prefix = "0?" if number < 10 else ""
        pattern = rf"\b{prefix}{number} {day[2]}\b"
        return any(re.search(pattern, plain(field)) for field in fields)
    phrase = conjunctions(term)
    for field in fields:
        text = plain(field)
        if term in text or (" and " in phrase and phrase in conjunctions(text)):
            return True
    return False


def record(block, updated):
    heading, = re.findall(r"<h2>(.*?)</h2>", block, re.S)
    stamp, = re.findall(r"<h3>(.*?)</h3>", block, re.S)
    day = datetime.strptime(visible_text(stamp), "%d %B %Y").date()
    # A paragraph can precede h3. Keep it, even when it contains another party.
    parts = re.findall(r"<p\b[^>]*>(.*?)</p>", block, re.S)
    paragraphs = [visible_text(p) for p in parts if visible_text(p)]
    tail = re.sub(r"<(?:h[23]|p)\b[^>]*>.*?</(?:h[23]|p)>", "", block, flags=re.S)
    if (day > updated or not visible_text(heading) or len(paragraphs) < 2 or visible_text(tail)
            or not re.search(r"convict|fined|sentenced|penalty|order", paragraphs[-1], re.I)
            or len(parts) != block.count("<p") or len(parts) != block.count("</p>")
            or "\ufffd" in html.unescape(block)
            or re.search(r"<(?:del|strike|s)\b|<[^>]*(?:line-through|\shidden\b|display\s*:\s*none|"
                         r"visibility\s*:\s*hidden)", block, re.I)):
        raise ValueError("unverified case")
    return dict(heading=visible_text(heading), heading_date=day.isoformat(), paragraphs=paragraphs)


def parse(page, today):
    if "</html>" not in page or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b""", page, re.I):
        raise ValueError("Incomplete or paginated source")
    stamp, = re.findall(r'<meta name="DCTERMS.modified" content="([^"]+)"', page)
    updated = date.fromisoformat(stamp)
    if updated > today:
        raise ValueError("Future page modification date")
    _, section = page.split("<h2>Prosecution summaries</h2>")
    section, end, _ = section.partition("<!-- Asset Contents End -->")
    section = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", section, flags=re.S | re.I)
    if not end or "updated every three months" not in section:
        raise ValueError("Changed summaries section")
    items = re.findall(r'<div id="((?:component|content_container)_\d+)">(.*?)</div>', section, re.S)
    if (len(set(k for k, _ in items)) != len(items)
            or page.count("\ufffd") != sum(b.count("\ufffd") for _, b in items)
            or any(section.count(tag) != sum(b.count(tag) for _, b in items) for tag in ("<h2", "<h3"))
            or len(items) != len(re.findall(r'<div id="(?:component|content_container)_', section))):
        raise ValueError("Unrecognised or repeated summary containers")
    rows, skipped = [], []
    for key, block in items:
        if not html.unescape(block).strip():
            continue
        try:
            if "<div" in block:
                raise ValueError("nested case")
            rows.append(dict(anchor=key, case_url=f"{URL}#{key}", **record(block, updated)))
        except ValueError:
            skipped.append(key)
    if not rows:
        raise ValueError("No verifiable summaries")
    newest = max(row["heading_date"] for row in rows)
    note = NOTE
    if (today - updated).days > 125 or (today - date.fromisoformat(newest)).days > 185:
        note += " Old quarterly data. Check the modification and newest heading dates."
    notices = sorted({visible_text(x) for x in re.findall(r"<p>(This section references [^<]*.*?)</p>", section, re.S)})
    return rows, dict(latest_data=stamp, newest_heading=newest, source_notices=notices,
                      partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), readable=len(rows), note=note)


def run(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="heading or paragraph text, or a full date such as 5 August 2026")
    parser.add_argument("--year", help="four-digit heading year")
    parser.add_argument("--limit", type=int, default=5, help="1–25, default 5")
    parser.add_argument("--offset", type=int, default=0, help="number of matches to skip")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "SafeWork NSW", licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Enter nonblank search text")
        if args.year is not None and not re.fullmatch("20[0-9]{2}", args.year):
            raise Invalid("Use a four-digit heading year")
        if not 1 <= args.limit <= 25 or args.offset < 0:
            raise Invalid("Use --limit 1–25 and --offset 0 or greater")
        today = today or datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = read_page(URL, allowed_hosts={HOST}, timeout=20, max_bytes=3000000)
        rows, details = parse(page, today)
        meta.update(details)
        found = [r for r in rows if r["heading_date"].startswith(args.year or "") and matches(r, term)]
        selected = found[args.offset:args.offset + args.limit]
        if not selected:
            if meta["partial"]:
                raise ValueError("No verified match at this offset in incomplete source")
            raise Invalid("No matching published summaries at this offset")
        next_offset = args.offset + len(selected)
        more = next_offset < len(found)
        meta.update(total=len(found), returned=len(selected), offset=args.offset, paging_finished=not more,
                    next_offset=next_offset if more else None)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone data", meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected response: {exc}", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify SafeWork NSW summaries: {exc}", meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
        if data["meta"].get("partial"):
            print("Skipped", data["meta"]["skipped_count"], *data["meta"]["skipped"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(URL, CREDIT)
        print("Modified {latest_data} | retrieved {retrieved_at} | {returned} of {total} matches | "
              "next offset {next_offset}".format(**meta))
        print(meta["note"])
        for notice in meta["source_notices"]:
            print(notice)
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print("\nHeading date", row["heading_date"], "|", row["heading"], row["case_url"])
            print(*row["paragraphs"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
