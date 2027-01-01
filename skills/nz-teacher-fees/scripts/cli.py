#!/usr/bin/env python3
"""Read the Teaching Council fee and levy tables with their funding statements."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

# A rel attribute can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])""", re.I)
OWNER = "Teaching Council of Aotearoa New Zealand"
HOST = "teachingcouncil.nz"
URL = ("https://teachingcouncil.nz/en/maintain-my-practising-certificate/"
       "role-requirements-and-responsibilities/fees-and-levy-information")
NOTE = ("NZD including GST. Listed charges only. Keep the table's funding wording and date limits. "
        "Personal amounts payable, prior balances and page update date unknown.")
DATE = r"(\d{1,2} [A-Za-z]+ \d{4})"


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def elements(tag, block):
    tags = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", block, re.S)
    if (not tags or len(tags) != len(re.findall(rf"<{tag}\b", block))
            or len(tags) != block.count(f"</{tag}>")):
        raise ValueError(f"Incomplete {tag} in fee schedule")
    return tags


def paragraphs(block):
    return [clean(x) for x in elements("p", block)]


def entries(row):
    left, right = elements("td", row)
    labels, amounts = paragraphs(left), paragraphs(right)
    if (clean(left).replace(" ", "") != "".join(labels).replace(" ", "")
            or clean(right).replace(" ", "") != "".join(amounts).replace(" ", "")):
        raise ValueError("Unexpected content in fee cells")
    if len(labels) == 1 and len(amounts) == 1 and labels[0]:
        if "(LAT)" in labels[0]:
            raise ValueError("Missing LAT durations")
        return [(labels[0], amounts[0])]
    # The first paragraph is the LAT label opposite a blank. Align by paragraph
    # index before dropping any empty cells so a lost price cannot shift a fee.
    if ("(LAT)" not in labels[0] or labels[1:] != ["one year", "two years", "three years", ""]
            or len(amounts) != 5 or amounts[0] or amounts[-1]):
        raise ValueError("Cannot verify LAT duration and amount alignment")
    return [(labels[0] + " " + labels[i], amounts[i]) for i in range(1, 4)]


def parse(page, today):
    if ("</html>" not in page or NEXT_PAGE.search(page)
            or re.search(r"""rowspan=|colspan=""", page, re.I)):
        raise ValueError("Changed or incomplete Teaching Council page")
    (intro, first, second), = re.findall(
        r"<h2>Fees and levy table\s*</h2>(.*?)<h2>Fee and levy - Table one</h2>"
        r"(.*?)<h2>Fee and levy - Table two</h2>(.*?)<h2>Related links</h2>", page, re.S)
    notes = [paragraphs(intro), paragraphs(second.split("<table")[0])]
    if ("Table one are covered by" not in notes[0][0] or "Table two are not covered by" not in notes[1][0]
            or not all("Budget 2025" in group[0] for group in notes)
            or any("\ufffd" in line for group in notes for line in group)):
        raise ValueError("Funding statements changed")
    (start, end), = re.findall("between " + DATE + " and " + DATE, " ".join(notes[0]))
    begin, finish = (datetime.strptime(d, "%d %B %Y").date() for d in (start, end))
    if today < begin or finish < begin:
        raise ValueError("Invalid or future funding period")
    rows, skipped = [], []
    seen = set()
    categories = (("renew", "ITE", "provisional", "LAT", "registration only"),
                  ("Late fee", "review", "Overseas"))
    for index, section in enumerate((first, second)):
        table, = elements("table", section)
        header, = elements("thead", table)
        heading_row, = elements("tr", header)
        titles = [clean(cell) for cell in elements("th", heading_row)]
        heading = "Charges" if index else f"New fee and levy charges for the period {start} to {end}"
        if titles != [heading, "Total fee and levy (including GST)"]:
            raise ValueError("Unexpected period, heading or GST basis")
        body, = elements("tbody", table)
        records = elements("tr", body)
        if elements("tr", table) != [heading_row, *records]:
            raise ValueError("Unexpected rows outside the fee table body")
        labels = []
        for position, raw in enumerate(records, 1):
            try:
                pairs = entries(raw)
            except ValueError:
                left = re.search(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
                name = clean(left[1].split("</p>")[0]) if left else ""
                labels.append(name if "\ufffd" not in name else "")
                skipped.append(f"Table {index+1} row {position} ({name or 'unknown charge'})")
                continue
            for label, amount in pairs:
                labels.append(label if "\ufffd" not in label else "")
                if "\ufffd" in label or not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", amount):
                    skipped.append(f"Table {index+1} row {position} ({label})")
                    continue
                rows.append(dict(table=index+1, charge=label, total_nzd_incl_gst=amount[1:]))
        # A skipped amount still has a label. Check it before assigning funding.
        for label in filter(None, labels):
            if label in seen:
                raise ValueError("Duplicate charge in fee tables")
            seen.add(label)
            if any(term in label for term in categories[1-index]):
                raise ValueError("Fee category moved between funding tables")
        missing = [term for term in categories[index] if not any(term in label for label in labels)]
        if len(missing) > labels.count("") or not any(r["table"] == index+1 for r in rows):
            raise ValueError("Expected fee categories missing or moved")
    return rows, dict(table_one_funding=notes[0], table_two_funding=notes[1],
                      partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                      table_one_from=begin.isoformat(), table_one_to=finish.isoformat())


def matches(term, charge):
    label = plain(charge)
    if term == "lat":  # Distinguish the acronym from the late fee.
        return "(lat)" in label
    if term in label:
        return True
    if term in ("renewal", "renewal fee", "certificate renewal", "practising certificate renewal"):
        return "renew" in label
    if term == "review fee":
        return "review" in label
    if term in ("ite graduate", "ite graduates"):
        return "(ite) graduate" in label
    duration = re.fullmatch(r"(?:lat )?(one|two|three|[123]) ?(?:years?|yrs?)(?: lat)?", term)
    if duration:
        number = {"1": "one", "2": "two", "3": "three"}.get(duration[1], duration[1])
        return "(lat)" in label and number + " year" in label
    return False


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Charge label, renewal, review fee, ITE graduate or LAT duration")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise Invalid("Enter part of a charge label")
        page = fetch_text(URL)
        today = nztime.now().date()
        rows, notes = parse(page, today)
        warning = NOTE
        if today.isoformat() > notes["table_one_to"]:
            warning += " Stale table one funding period. Current charges and funding unknown."
        term = plain(args.search)
        selected = [r for r in rows if matches(term, r["charge"])]
        if notes["partial"]:
            warning += f" Skipped {notes['skipped_count']}: {', '.join(notes['skipped'])}."
            if not selected:
                return error_envelope(6, "No verified match. " + warning, provenance(URL, OWNER))
        if not selected:
            raise Invalid("No matching fee label. Omit --search for both tables.")
        meta = provenance(URL, OWNER, licence="No open licence identified")
        meta.update(notes, total=len(rows), returned=len(selected), paging_complete=True,
                    latest_data=None, zone="Pacific/Auckland", note=warning)
        return result_envelope(selected, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6,
                              str(exc) if isinstance(exc, Invalid) else "Cannot verify current fee tables and funding period",
                              provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL, meta["retrieved_at"])
        print("{returned} of {total} charges.".format(**meta), meta["note"])
        for key in ("table_one_funding", "table_two_funding"):
            print(*meta[key], sep="\n")
        for r in data["results"]:
            print("Table {table} | {charge} | NZD {total_nzd_incl_gst}".format(**r))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
