#!/usr/bin/env python3
"""Read the Dunedin City Council waste disposal fee schedule."""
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
URL = f"https://{HOST}/services/fees-and-charges/waste-and-environmental-solutions"
OWNER = "Dunedin City Council"
NOTE = ("NZD including GST. Keep the section, units and any ETS wording with each charge. "
        "Rates do not confirm acceptance or establish a final bill. No littering fines.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def aliases(text):
    text = re.sub(r"\bclean fill\b", "cleanfill", text)
    text = re.sub(r"\bewaste\b", "e waste", text)
    return re.sub(r"(?<=\d) +(?=(?:kg|lt)\b)", "", text)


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
    # Fall back to whole words across both cells, so oil cannot match soil.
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


def read_table(table, now):
    if WITHDRAWN.search(table.partition("<tbody>")[0]):
        raise ValueError("Hidden table or withdrawn fee heading")
    columns, = re.findall(r"<thead>(.*?)</thead>", table, re.S)
    cols = re.findall(r"<th\b[^>]*>(.*?)</th>", columns, re.S)
    if len(cols) != 2 or cell_text(cols[0]):
        raise ValueError("Unexpected fee columns")
    year = now.year if now.month >= 7 else now.year - 1
    start, = re.findall(r"^([0-9]{4})/", cell_text(cols[1]))
    if int(start) > year:
        raise ValueError("Future schedule")
    period = f"{start}/{(int(start)+1) % 100:02d}"
    if cell_text(cols[1]) != f"{period} (GST Inclusive)" or f"Landfill charges {period} Fees and Charges" not in table:
        raise ValueError(f"Expected the {period} GST inclusive schedule")
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    rows = re.findall(r"<tr\b.*?</tr>", body, re.S)
    if len(rows) != body.count("<tr") or len(rows) != body.count("</tr>"):
        raise ValueError("Broken table structure")
    # A missing section boundary risks attributing charges to the previous site.
    boundaries = [r for r in rows if 'colspan="2"' in r and ("<strong" in r or not cell_text(r))]
    if len(boundaries) < 14:  # twelve sections and two separators
        raise ValueError("Incomplete waste fee sections")
    fees, skipped = [], []
    section = pending = None
    for number, row in enumerate(rows, 1):
        label = cell_text(row)
        withdrawn = WITHDRAWN.search(row)
        full_width = 'colspan="2"' in row and row.count("<td") == 1
        heading = full_width and "<strong>" in row and "</strong>" in row
        if pending:
            if full_width and label == "As per recovery costs" and not withdrawn:
                fees.append(dict(section=pending, item="e-Waste", price=label))
                pending = None
                continue
            skipped.append(f"{pending} — missing or unverified recovery charge")
            pending = None
            if full_width and not heading:
                continue
        if 'colspan="2"' in row:
            section = None
            if full_width and (not label or label == "Waste and Environmental Solutions"):
                continue
            if heading and "$" not in label:
                if not withdrawn:
                    if "e-Waste" in label:
                        pending = label
                    else:
                        section = label
                continue
        else:
            cells = re.findall(r'<td headers="(table\d+r1c)(\d+)">(.*?)</td>', row, re.S)
            if (section and len(cells) == row.count("<td") == 2 and cells[0][0] == cells[1][0]
                    and [col for _, col, _ in cells] == ["1", "2"] and not withdrawn):
                item, price = (cell_text(cell) for _, _, cell in cells)
                if item and re.fullmatch(r"\$\d{1,3}(?:,\d{3})*\.\d\d", price):
                    fees.append(dict(section=section, item=item, price=price))
                    continue
        skipped.append(f"Row {number} {label[:120]}")
    if pending:
        skipped.append(f"{pending} — missing recovery charge")
    if not fees:
        raise ValueError("No verifiable charges")
    return period, fees, skipped, int(start) < year


def parse(page, now):
    if "</html>" not in page or "\ufffd" in page or re.search(r"""rel=["']?next\b|class="[^"]*pagination""", page, re.I):
        raise ValueError("Incomplete or paginated schedule")
    stamp, = re.findall(r'<div class="article-date">Last updated: ([^<]+)</div>', page)
    modified = datetime.strptime(stamp, "%d %b %Y %I:%M%p").replace(tzinfo=nztime.NZ)
    if modified > now:
        raise ValueError("Future page update")
    article, = re.findall(r"<article>(.*?)</article>", page, re.S)
    article = re.sub(r"<!--.*?-->", "", article, flags=re.S)
    tables = re.findall(r"<table\b.*?</table>", article, re.S)
    if len(tables) != article.count("<table") or len(tables) != article.count("</table>"):
        raise ValueError("Malformed tables")
    # Littering penalties have a different basis and date.
    table, = [t for t in tables if 'title="Littering Offences ' not in t.split(">", 1)[0]]
    if 'title="Waste and Environmental Solutions - Landfill charges ' not in table.split(">", 1)[0]:
        raise ValueError("Wrong fee table")
    period, fees, skipped, stale = read_table(table, now)
    meta = provenance(URL, OWNER, latest_data=modified.isoformat())
    meta.update(fee_period=period, currency="NZD", gst_inclusive=True, note=NOTE + (
                    " Stale fee year. Current charges unknown." if stale else ""),
                total=len(fees) + len(skipped), partial=bool(skipped), skipped_count=len(skipped),
                skipped=skipped, paging_complete=True)
    return fees, meta


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Case-insensitive text in a section or fee label")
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
        if not matches:
            if meta["partial"]:
                raise ValueError("No verified match in partial table")
            raise Invalid("No matching fee label. Omit --search to see the schedule.")
        meta["returned"] = len(matches)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify waste fees. {exc}", provenance(URL, OWNER))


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
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
