#!/usr/bin/env python3
"""Read Marlborough GP and urgent care fees by practice."""
from collections import Counter
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.marlboroughpho.org.nz"
URL = "https://www.marlboroughpho.org.nz/pricing"
OWNER = "Marlborough Primary Health"
AGES = ["0–13 Years", "14–17 Years", "18+ Years"]
URGENT = "Marlborough Urgent Care Centre"
NOTE = "NZD per consultation. CSC = Community Services Card. Undated fees may be outdated."


WITHDRAWN = re.compile(
    r"<(?:s|strike|del)\b|<[^>]*(?:\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden|line-through)|\ufffd", re.I
)
PAGING = re.compile(
    r"""<(?:a|link)\b[^>]*?(?:\srel\s*=\s*['"]?(?:[\w-]+\s+)*next\b|[?&](?:amp;)?(?:page|offset|start)=\d)""",
    re.I,
)


def endpoint(url):
    parts = urlsplit(url)
    path = tuple(unquote(segment) for segment in parts.path.removesuffix("/").split("/"))
    return parts.scheme, parts.hostname, parts.port or 443, path, parts.query


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if endpoint(final) != endpoint(url):
        raise ValueError("Redirect changed the requested URL")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fee(cell):
    value = clean(cell)
    if value in ("Free", "N/A"):
        return value
    pair = re.fullmatch(r'<span class="fee-standard">(\$\d+\.\d\d(?!\d)[^<]*)</span>\s*'
                        r'<span class="fee-csc">(\$\d+\.\d\d)</span>'
                        r'(?:\s*<span class="row-note">([^<]+)</span>)?', cell.strip())
    if pair:
        standard, csc, note = pair.groups()
        return f"Standard {clean(standard)} / CSC {csc}" + (f" | {clean(note)}" if note else "")
    visitor = re.fullmatch(r'<span class="visitor-rates">(.+)</span>', cell.strip(), re.S)
    if visitor:
        rates = re.split(r"<br\s*/?>", visitor[1])
        if all(re.fullmatch(r"[^<>:]+: \$\d+\.\d\d", rate) for rate in rates):
            return " | ".join(map(clean, rates))
    raise ValueError("Missing or unrecognised fee")


def parse(page, skipped=None, *, location_filter=False):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if skipped is None:
        skipped = []
    visible = clean(page)
    if re.search(r"\b(?:service unavailable|under maintenance|unable to load|failed to load|server error)\b",
                 visible, re.I):
        raise ValueError("Fee schedule unavailable")
    if PAGING.search(page):
        raise ValueError("Unexpected pagination")
    tables = re.findall(r'<table class="mph-fee-table">(.*?)</table>', page, re.S)
    if len(tables) != 2 or page.count("<table") != 2 or "</html>" not in page:
        raise ValueError("Incomplete pricing page")
    rows = []
    counts = Counter()
    for urgent, table in enumerate(tables):
        body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
        if WITHDRAWN.search(re.sub(r"<tbody>.*?</tbody>", "", table, flags=re.S)):
            raise ValueError("Hidden or withdrawn fee information")
        caption, = re.findall(r"<caption>(.*?)</caption>", table, re.S)
        title, note = caption.split('<span class="row-note"', 1)
        note = clean("<span" + note)
        headers = [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
        expected = ["", *AGES] if urgent else ["Practice", *AGES, "Nurse Consult", "Visitor Fee"]
        if ([plain(h) for h in headers] != [plain(h) for h in expected]
                or clean(title) != (URGENT if urgent else "GP Practice Fees")
                or ("enrolled Marlborough patients" if urgent else "Community Services Card") not in note):
            raise ValueError("Changed fee table headings or conditions")
        blocks = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
        if (re.sub(r"<tr\b[^>]*>.*?</tr>", "", body, flags=re.S).strip()
                or len(blocks) + 1 != table.count("<tr")):
            raise ValueError("Incomplete fee table")
        for index, block in enumerate(blocks, 1):
            cells = re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)
            label = f"{clean(title)} row {index}"
            try:
                if not cells:
                    raise ValueError("No fee cells")
                name, info = cells[0].split('<span class="practice-meta">')
                name, info = clean(name), clean(info)
                withdrawn = WITHDRAWN.search(block)
                if name:
                    label += f" ({name})"
                    if not withdrawn and (not urgent or name == "Enrolled Patient Fee"):
                        counts[plain(URGENT if urgent else name)] += 1
                if (len(cells) != len(expected) or block.count("<td") != len(cells)
                        or withdrawn or re.search(r"\b(?:colspan|rowspan)=", block)
                        or not name or not info or (urgent and name != "Enrolled Patient Fee")):
                    raise ValueError("Unverified fee row")
                fees = {k: fee(v) for k, v in zip(expected[1:], cells[1:])}
                row = dict(practice=URGENT if urgent else name, details=clean(cells[0]) if urgent else info,
                           conditions=note, fees=fees)
                if location_filter:
                    address(row)
                rows.append(row)
            except ValueError:
                skipped.append(label)
    skipped.extend(r["practice"] + " (duplicate)" for r in rows if counts[plain(r["practice"])] > 1)
    rows = [r for r in rows if counts[plain(r["practice"])] == 1]
    if not rows and skipped:
        raise ValueError("No verifiable fee rows")
    if len(rows) < 2 or not any(r["practice"] == URGENT for r in rows):
        if re.search(r"\b(?:unavailable|maintenance|try again|service error)\b", visible, re.I):
            raise ValueError("Fee schedule unavailable")
    return rows


def address(row):
    # The urgent care address is in its caption. Exclude phone, hours and fee notes.
    text = row["conditions"] if row["practice"] == URGENT else row["details"]
    parts = text.split("·")
    if len(parts) < (3 if row["practice"] == URGENT else 2) or not parts[1].strip():
        raise ValueError("Unrecognised location for " + row["practice"])
    return parts[1].strip()


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--practice", help="part of a practice name")
    parser.add_argument("--location", help="part of a listed street address or town")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.practice is not None and not plain(args.practice):
            raise Invalid("Supply a practice name")
        if args.location is not None and not plain(args.location):
            raise Invalid("Supply a location")
        page = fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=2000000)
        skipped = []
        rows = parse(page, skipped, location_filter=bool(args.location))
        total = len(rows) + len(skipped)
        missing = ""
        if not total:
            missing = " No fees listed. Charges unknown."
        elif not any(row["practice"] == URGENT for row in rows):
            missing = " No urgent fees listed. Charges unknown."
        elif len(rows) == 1:
            missing = " No GP practice fees listed. Charges unknown."
        if skipped:
            missing = missing.replace("fees listed", "fees verified")
            missing += f" Skipped {len(skipped)} fee rows: " + ", ".join(skipped)
        if (args.practice or args.location) and total:
            rows = [r for r in rows if plain(args.practice) in plain(r["practice"])
                    and (not args.location or plain(args.location) in plain(address(r)))]
            if not rows:
                if missing:
                    raise ValueError("No verified match in incomplete fee tables." + missing)
                raise Invalid("No matching practice. Omit filters to list names and addresses.")
        meta = provenance(URL, OWNER)
        meta.update(total=total, returned=len(rows), paging_complete=True, partial=bool(total and missing),
                    skipped=skipped, skipped_count=len(skipped), notice=NOTE + missing)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify fees ({exc})", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["returned"], "of", meta["total"], "rows on one page")
        print(meta["notice"])
        last = None
        for row in data["results"]:
            if last != row["conditions"]:
                last = row["conditions"]
                print(last)
            print(row["practice"], row["details"], sep=" | ")
            for label, amount in row["fees"].items():
                print(" ", label, amount, sep="  ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
