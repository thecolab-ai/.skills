#!/usr/bin/env python3
"""Read Auckland Council casual fees by leisure centre or activity."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.aucklandleisure.co.nz"
URL = "https://www.aucklandleisure.co.nz/prices-and-membership/"
# Page has no published total. Recheck on structural changes.
COUNTS = (22, 85, 449)
AMOUNT = r"\$(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?"
PRICE = re.compile(AMOUNT + r"(?: per (?:person|child|hour)| for a two-hour session, includes pool entry"
                   r"| \+ (?:" + AMOUNT + r"|pool entry fees) per person)?")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def normalise(value):
    return plain(value)


def table_rows(centre, block, skipped):
    match = re.fullmatch(
        r"(.*?)</h5>\s*<table\b[^>]*>\s*<caption[^>]*>(.*?)</caption>\s*"
        r"<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>\s*</table>(.*)", block, re.S)
    if not match:
        raise ValueError("Unrecognised pricing table")
    title, caption, head, body, after = match.groups()
    title, note = text(title), text(after)
    if re.search(r"<(?:s|strike|del)\b|line-through", head, re.I):
        raise ValueError("Withdrawn price heading")
    headers = [text(x) for x in re.findall(r"<th>(.*?)</th>", head, re.S)]
    if (not title or text(caption) != title or len(headers) < 2 or not all(headers)
            or len(set(headers)) != len(headers) or len(re.findall(r"<t[hd]\b", head, re.I)) != len(headers)):
        raise ValueError("Check pricing headers")
    lines = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not lines or len(lines) != body.count("<tr"):
        raise ValueError("Incomplete price rows")
    mobile_headers = {text(h) for h in re.findall(r'<div class="reflow-header">(.*?)</div>', body, re.S)}
    if len(lines) > 1 and not mobile_headers.issuperset(headers[1:]):
        raise ValueError("Unverified fee headings")
    entries = []
    for number, line in enumerate(lines, 1):
        cells = re.findall(r"<td>(.*?)</td>", line, re.S)
        label = text(cells[0]) if cells and "reflow-header" not in cells[0] else ""
        identifier = f"{centre} / {title} / {label or f'row {number}'}"
        if (len(cells) != len(headers) or len(re.findall(r"<t[hd]\b", line, re.I)) != len(headers) or not label
                or re.search(r"<(?:s|strike|del)\b|line-through", line, re.I)):
            skipped.append(identifier)
            continue
        warnings = []
        prices = {}
        for header, cell in zip(headers[1:], cells[1:]):
            match = re.fullmatch(r'\s*<div class="reflow-header">(.*?)</div>\s*<div>(.*?)</div>\s*', cell, re.S)
            if not match or text(match[1]) != header or not text(match[2]):
                break
            value = text(match[2])
            if value.lower() in ("free", "n/a", "-") or PRICE.fullmatch(value):
                prices[header] = value
            else:
                prices[header] = None
                warnings.append(f"{header} unknown. Source shows {value}")
        if len(prices) != len(headers) - 1:
            skipped.append(identifier)
            continue
        if "*" in label and not note:
            warnings.append("Starred entry without a note under this table. Conditions unknown.")
        entries.append(dict(centre=centre, table=title, entry=label, prices=prices,
                            table_note=note or None, warnings=warnings))
    return entries


def parse(page, skipped=None):
    page = visible_html(page, prices=True)
    if skipped is None:
        skipped = []
    if page.count("</html>") != 1 or "\ufffd" in page:
        raise ValueError("Incomplete page")
    page = re.sub(r"<(script|style|svg)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S | re.I)
    if re.search(
            r"""pagination|\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])|load[- ]more|next page|(?:\?|&(?:amp;)?)page=""", page, re.I):
        raise ValueError("Unexpected pagination")
    section, = re.findall(r"<h2>Our casual prices</h2>(.*?)<h2>Membership prices</h2>", page, re.S)
    outside_rows = re.sub(r"<tr>.*?</tr>", "", section, flags=re.S)
    if re.search(r"<(?:s|strike|del)\b|line-through", outside_rows, re.I):
        raise ValueError("Withdrawn price information")
    sections = section.split('<div class="reveal">')
    if text(sections[0]):
        raise ValueError("Additional price conditions")
    rows, centres = [], set()
    for part in sections[1:]:
        before, *tables = re.split(r"<h5\b[^>]*>", part)
        button, = re.findall(r"<button\b[^>]*>(.*?)</button>", before, re.S)
        centre = text(button)
        if not centre or centre in centres or text(before) != centre or not tables:
            raise ValueError("Incomplete or repeated centre")
        centres.add(centre)
        for block in tables:
            rows.extend(table_rows(centre, block, skipped))
    unique = {(r["centre"], r["table"], r["entry"]) for r in rows}
    counts = len(centres), section.count("<table"), len(rows) + len(skipped)
    if not rows or counts != COUNTS or len(unique) != len(rows):
        raise ValueError("Changed or duplicated price list")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--centre", help="part of a centre name")
    parser.add_argument("--item", help="part of an entry, table title or fee column")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "Auckland Council", licence="© Auckland Council")

    try:
        args = parser.parse_args(argv)
        if any(s is not None and not normalise(s) for s in (args.centre, args.item)):
            raise InputError("Supply a non-empty centre or item")
        centre, item = normalise(args.centre or ""), normalise(args.item or "")
        page = fetch_text(URL)
        skipped = []
        rows = parse(page, skipped)
        selected = [r for r in rows if centre in normalise(r["centre"])
                    and any(item in normalise(label) for label in (r["table"], r["entry"], *r["prices"]))]
        if not selected:
            if skipped:
                raise ValueError("Incomplete price list")
            tables = sorted({r["table"] for r in rows if centre in normalise(r["centre"])})
            hint = ". Available tables: " + ", ".join(tables) if tables else ""
            raise InputError("No matching centre or item under Our casual prices" + hint)
        warnings = ["Undated NZD prices. Keep table notes and fee units. Dashes and n/a are not free admissions."]
        if skipped:
            warnings.append(f"Skipped {len(skipped)}: " + "; ".join(skipped))
        if any(row["warnings"] for row in selected):
            warnings.append("Some rows have unresolved amounts or conditions. Keep their warnings.")
        return result_envelope(selected, dict(meta(), total=len(selected), listed=len(rows) + len(skipped),
                                              centres=COUNTS[0], skipped_count=len(skipped), skipped=skipped,
                                              latest_data=None, timezone="Pacific/Auckland", currency="NZD",
                                              paging_complete=not skipped, warnings=warnings))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Unable to verify the casual price tables. Check the council page.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("© {publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} of {listed} entries across {centres} centres | NZD | Pacific/Auckland".format(**info))
        for warning in info["warnings"]:
            print(warning)
        last = None
        for row in result["results"]:
            heading = row["centre"], row["table"]
            if last != heading:
                print(*heading, sep=" | ")
                if row["table_note"]:
                    print(row["table_note"])
                last = heading
            print(row["entry"], *(k + " " + (v or "unknown") for k, v in row["prices"].items()), sep=" | ")
            for warning in row["warnings"]:
                print(warning)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
