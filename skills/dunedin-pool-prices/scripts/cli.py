#!/usr/bin/env python3
"""Read the Dunedin City Council aquatic services fee schedule."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime
import nzfetch

HOST = "www.dunedin.govt.nz"
URL = f"https://{HOST}/services/fees-and-charges/aquatic-services"
OWNER = "Dunedin City Council"
NOTE = ("NZD including GST. Annual schedule only. Search matches wording, not pool coverage. "
        "Check facility conditions, concessions and any additional entry charges with the pool.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def aliases(text):
    return re.sub(r"\bte puna o whakaehu\b", "whakaehu", text)


def search_fees(fees, term):
    if not term:
        return fees
    # Keep literal substring matches even when an alias rewrites part of a label.
    literal, term = term, aliases(term)
    labelled, matches = [], []
    for row in fees:
        section, item = plain(row["section"]), plain(row["item"])
        site, fee = aliases(section), aliases(item)
        if literal in section or literal in item or term in site or term in fee:
            matches.append(row)
        labelled.append((row, site, fee))
    if matches or " " not in term:
        return matches
    # A pool name and ticket type often appear in separate cells.
    words = [re.compile(r"(?<!\w)" + re.escape(w) + r"(?!\w)") for w in term.split()]
    return [r for r, section, item in labelled if all(w.search(section + " " + item) for w in words)]


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


WITHDRAWN = re.compile(r"<(?:template|script|style|s|strike|del)\b|<[^>]*\shidden(?:[\s=>])"
                       r"|display\s*:\s*none|visibility\s*:\s*hidden|line-through", re.I)


def cell_text(fragment):
    text = re.sub(r"<br\s*/?>", " ", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def read_table(table, index, fees, notes, skipped):
    if WITHDRAWN.search(table.partition("<tbody>")[0]):
        raise ValueError("Hidden table or withdrawn fee heading")
    head, = re.findall(r"<thead>(.*?)</thead>", table, re.S)
    cols = re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)
    if len(cols) != 2 or cell_text(cols[0]):
        raise ValueError("Unexpected fee columns")
    year = re.fullmatch(r"(20\d\d)/(\d\d) \(GST Inclusive\)", cell_text(cols[1]))
    if not year or (int(year[1]) + 1) % 100 != int(year[2]):
        raise ValueError("Unknown fee period or GST basis")
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    rows = re.findall(r"<tr\b.*?</tr>", body, re.S)
    if not rows or len(rows) != body.count("<tr") or len(rows) != body.count("</tr>"):
        raise ValueError("Broken table structure")
    section = None
    for number, row in enumerate(rows, 1):
        label = cell_text(row)
        if WITHDRAWN.search(row):
            if "colspan" in row:
                section = None
            skipped.append(f"Table {index} row {number} hidden or struck through: {label[:100]}")
            continue
        if 'colspan="2"' in row and row.count("<td") == 1:
            if not label or label == "Aquatic Services":
                section = None
                continue
            if "<strong" in row:
                section = label
                continue
            if label.startswith("Swim Teacher travel charge") and section:
                notes.append(f"{section} — {label}")
                continue
            section = None
        cells = re.findall(r'<td headers="(table\d+r1c)(\d+)">(.*?)</td>', row, re.S)
        if (section and len(cells) == row.count("<td") == 2 and cells[0][0] == cells[1][0]
                and [col for _, col, _ in cells] == ["1", "2"]):
            item, price = (cell_text(cell) for _, _, cell in cells)
            if item and re.fullmatch(r"Free|\$\d{1,3}(?:,\d{3})*\.\d\d", price):
                fees.append(dict(section=section, item=item, price=price))
                continue
        # A lone labelled item with a missing price is still a fee, not a new heading.
        if row.count("<td") != 2 and not (len(cells) == 1 and "<strong" not in row and "colspan" not in row):
            section = None
        skipped.append(f"Table {index} row {number} {label[:100]}")
    return year[1] + "/" + year[2]


def parse(page, now):
    if "</html>" not in page or "\ufffd" in page or re.search(r'rel=["\']next', page, re.I):
        raise ValueError("Incomplete or paginated schedule")
    stamp, = re.findall(r'<div class="article-date">Last updated: ([^<]+)</div>', page)
    modified = datetime.strptime(stamp, "%d %b %Y %I:%M%p").replace(tzinfo=nztime.NZ)
    if modified > now:
        raise ValueError("Future page update")
    article, = re.findall(r"<article>(.*?)</article>", page, re.S)
    article = re.sub(r"<!--.*?-->", "", article, flags=re.S)
    tables = re.findall(r"<table\b.*?</table>", article, re.S)
    if not tables or len(tables) != article.count("<table") or len(tables) != article.count("</table>"):
        raise ValueError("Incomplete aquatic tables")
    if "Fees and charges for Aquatic Services" not in article:
        raise ValueError("Wrong fee schedule")
    tail = article.split("</table>")[-1]
    definitions, = re.findall(r"<h2>Identification and concession rate</h2>(.*?)</div>", tail, re.S)
    if WITHDRAWN.search(definitions):
        raise ValueError("Hidden or withdrawn concession information")
    notes = [cell_text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", definitions, re.S) if cell_text(p)]
    if not all(word in " ".join(notes).casefold() for word in ("card", "support person", "child", "family", "preschooler")):
        raise ValueError("Missing concession notes or definitions")
    fees, skipped = [], []
    periods = {read_table(t, i, fees, notes, skipped) for i, t in enumerate(tables, 1)}
    if len(periods) != 1 or not fees:
        raise ValueError("Mixed periods or no readable prices")
    period = periods.pop()
    start = now.year if now.month >= 7 else now.year - 1
    if int(period[:4]) > start:
        raise ValueError(f"Future schedule {period}. Check the council page.")
    coverage = " ".join(cell_text(row) for row in re.findall(r'<td colspan="2".*?</td>', article, re.S))
    if not all(key in coverage for key in ("Moana", "St Clair", "Whakaehu", "Port Chalmers", "Swim School")):
        raise ValueError("Cannot verify all pools and swim school sections")
    meta = provenance(URL, OWNER, latest_data=modified.isoformat())
    meta.update(fee_period=period, currency="NZD", gst_inclusive=True, notes=notes, note=NOTE + (
                    " Stale fee year. Current charges unknown." if int(period[:4]) < start else ""),
                total=len(fees) + len(skipped), partial=bool(skipped), skipped_count=len(skipped),
                skipped=skipped, paging_complete=True)
    return fees, meta


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Search sections, fee labels and council notes")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Enter nonblank search text")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=20)
        if final != URL:
            raise ValueError("Council schedule redirected")
        page = raw.decode("utf-8")
        fees, meta = parse(page, now or datetime.now(nztime.NZ))
        matches = search_fees(fees, term)
        meta["matched_notes"] = [note for note in meta["notes"]
                                 if term and (term in plain(note) or aliases(term) in aliases(plain(note)))]
        if not matches and not meta["matched_notes"]:
            if meta["partial"]:
                raise ValueError("No verified match in partial table")
            raise Invalid("No matching fee label or note. Omit --search to see the schedule.")
        meta["returned"] = len(matches)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify aquatic fees. {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL)
        print("{fee_period} | updated {latest_data} | retrieved {retrieved_at}".format(**meta))
        print("{returned} of {total} rows | single page".format(**meta), meta["note"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(row["section"], row["item"], row["price"], sep=" | ")
        if not data["results"]:
            print("Matching council notes")
        print(*(meta["notes"] if data["results"] else meta["matched_notes"]), sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
