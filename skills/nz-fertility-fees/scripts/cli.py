#!/usr/bin/env python3
"""Read one group of Fertility Associates NZ fee tables with its conditions."""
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

# HTML rel is a space-separated list of link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))""", re.I)

URL = "https://www.fertilityassociates.co.nz/treatment-costs-and-payment-options"
# The fee column is not consistent across the publisher's tables.
LAYOUT = {
    "consultations": ("treatment-costs", [("Doctor consults", 2)]),
    "tests": ("testing-fees", [(None, 2), (None, 2)]),
    "storage": ("frozen-storage-fees", [("Storage of sperm, eggs or embryos", 2),
                                       ("Storage of ovarian tissue", 2), (None, 2)]),
    "ivf": ("ivf-fees", [("Stage 1 base fees:", 3), ("What is included?", 2),
                         ("Not included:", 3), ("Extra non-standard medications:", 3),
                         ("Stage 2 base fee:", 3), ("Not included:", 2),
                         ("Using frozen eggs:", 2), ("When do I need to pay?", 3),
                         ("Stage 3 base fee:", 3), ("Not included:", 3),
                         ("When do I need to pay?", 3)]),
    "non-ivf": ("non-ivf-fees", [("Monitored ovulation cycle", 3), ("Fertility Boost™ package", 3),
                                 ("Intrauterine insemination", 3)]),
}
AMOUNT = r"\$ ?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?"
PRICE = re.compile(rf"(?:from )?{AMOUNT}(?:(?: *[-\u2010-\u2015] *| to ){AMOUNT})?"
                   r"(?: \((?:single|couple)\)| per four cycle package)?")
WITHDRAWN = re.compile(
    r"<(?:s|strike|del)\b|<[^>]*?(?:\bhidden\b|display\s*:\s*none|visibility\s*:\s*collapse|line-through)",
    re.I,
)
NOTE = ("NZD including GST. Effective date unknown. Prices can change without notice. "
        "These tables do not establish an individual quote or eligibility. "
        "Keep refund conditions, exclusions and estimates with fees.")


class Invalid(ValueError):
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


def group_name(value):
    return plain(value).replace(" ", "-")


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def section(page, group):
    if "</html>" not in page or NEXT_LINK.search(page) or re.search(r"[?&]page=", page, re.I):
        raise ValueError("Incomplete or paginated page")
    if "All fees are in NZ dollars and include gst." not in page:
        raise ValueError("Cannot verify NZD and GST")
    anchor, layout = LAYOUT[group]
    parts = re.split(r'<div id="([^"]+)" class="article-block --section-heading" data-scroll-nav-target>', page)
    sections = list(zip(parts[1::2], parts[2::2]))
    block, = [b for name, b in sections[:-1] if name == anchor]
    if any(WITHDRAWN.search(tag) for tag in re.findall(r"<(?:table|tbody)\b[^>]*>", block, re.I)):
        raise ValueError("Hidden or withdrawn fee table")
    tables = re.split(r"<table\b[^>]*>(.*?)</table>", block, flags=re.S)
    if len(tables[1::2]) != len(layout) or block.count("<table") != len(layout):
        raise ValueError("Unrecognised fee tables")
    return tables


def read_cells(raw, width, group, heading, section):
    cells = [text(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)]
    if (len(cells) != width or raw.count("<td") != width or raw.count("</td>") != width
            or not any(cells) or "\ufffd" in raw or WITHDRAWN.search(raw)
            or re.search(r"rowspan|colspan", raw, re.I)):
        raise ValueError
    amounts = [i for i, value in enumerate(cells) if "$" in value]
    if group == "storage":
        if cells[0] in ("Payment", "Transportation"):
            if amounts or not cells[1]:
                raise ValueError
        elif heading:
            if cells != [heading, ""]:
                raise ValueError
        elif amounts != [1]:
            raise ValueError
        else:
            term, price = cells
            if term not in ("6 months", "7 years") and not term.startswith("5 years (prepaid)*"):
                raise ValueError
            interval = " per six months" if term == "7 years" else ""
            if not re.fullmatch(AMOUNT + interval, price):
                raise ValueError
        return cells
    if any(not PRICE.fullmatch(cells[i]) for i in amounts):
        raise ValueError
    if group in ("consultations", "tests"):
        if not cells[0] or (not heading and amounts != [1]):
            raise ValueError
    elif group == "non-ivf":
        if amounts and (amounts not in ([1], [1, 2]) or not cells[0]):
            raise ValueError
        if not amounts and not heading and section != "What is included?" and cells[1:] != [
                "Cost per cycle", "Estimated medication costs"]:
            raise ValueError
        if amounts and cells[0].startswith(("Monitored ovulation", "Unmonitored", "Cost per cycle")) and 2 not in amounts:
            raise ValueError
    elif amounts:
        if amounts != [width - 1] or not any(cells[:-1]):
            raise ValueError
    elif (heading.startswith("Stage ") and heading.endswith("base fee:")
          or (not heading and not cells[1])
          or (not heading and width == 2 and section != "What is included?" and cells[1] != "ask at clinic")
          or cells[1].startswith(("Set dosage:", "Egg donor addition"))):
        raise ValueError
    return cells


def parse(page, group):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "<!--" in page:
        raise ValueError("Unclosed HTML comment")
    tables = section(page, group)
    rows, skipped = [], []
    context = ""
    for index, (expected, width) in enumerate(LAYOUT[group][1], 1):
        before, table = tables[index * 2 - 2:index * 2]
        titles = re.findall(r'<div class="heading--copy wysiwyg">(.*?)</div>', before, re.S)
        if titles:
            context = text(titles[-1])
        if group == "tests" and not titles:
            raise ValueError("Missing test group")
        if group == "ivf" and expected.startswith("Stage ") and not context.startswith(expected[:7] + ":"):
            raise ValueError("Mismatched IVF stage")
        raw_rows = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
        if not raw_rows or len(raw_rows) != table.count("<tr"):
            raise ValueError("Incomplete table")
        if group == "non-ivf":
            if len(raw_rows) < 2 or text(raw_rows[1]) != "Cost per cycle Estimated medication costs":
                raise ValueError("Changed treatment and medication columns")
            context = expected
        if group == "storage":
            context = expected or ""
            if index == 3 and len(raw_rows) != 2:
                raise ValueError("Changed storage terms")
        heading = ""
        missing_heading = False
        for pos, raw in enumerate(raw_rows, 1):
            labels = [text(h) for h in re.findall(r"<h4>(.*?)</h4>", raw, re.S) if text(h)]
            if pos == 1 and expected and labels != [expected]:
                raise ValueError("Unexpected heading in fee table " + str(index))
            if group == "storage" and labels and (pos != 1 or not expected):
                raise ValueError("Unexpected storage category")
            try:
                if len(labels) > 1 or (missing_heading and not labels):
                    raise ValueError
                label = labels[0] if labels else ""
                cells = read_cells(raw, width, group, label, label or heading)
                if group == "storage" and index == 3 and cells[0] != ("Payment", "Transportation")[pos - 1]:
                    raise ValueError
                if label:
                    heading = label
                    missing_heading = False
            except ValueError:
                if group == "storage" and (pos == 1 or index == 3):
                    raise ValueError("Cannot verify storage category or terms")
                # Do not let excluded items inherit an earlier inclusion heading.
                if labels and (len(labels) == 1 or "$" not in raw):
                    missing_heading = True
                label = text(raw).split("$")[0].strip()[:75]
                skipped.append(f"Table {index} row {pos} ({label or heading or context})")
                continue
            # A refund is a separate line even if the previous heading was
            # "Not included" or "Extra non-standard medications".
            row_heading = "Refund" if re.match(r"^Refund\s*,", cells[0]) else heading
            rows.append(dict(table=index, row=pos, context=context, heading=row_heading, cells=cells))
    if not any("$" in cell for r in rows for cell in r["cells"]):
        raise ValueError("No verifiable prices")
    notes = []
    if group == "storage":
        note = text(tables[-1])
        if (not note.startswith("*The 5 years prepaid storage") or "refund" not in note
                or WITHDRAWN.search(tables[-1]) or "�" in note):
            raise ValueError("Missing or damaged prepaid storage terms")
        notes.append(note)
    if group == "non-ivf":
        note = text(tables[-1])
        if not note.startswith("Scanning:") or "Payment timings:" not in note:
            raise ValueError("Missing scan and payment notes")
        notes.append(note)
    policy, = re.findall(r"<p>Important to note:</p>(.*?)</ul>", page, re.S)
    if "Prices are subject to change without notice" not in policy or "refund" not in policy:
        raise ValueError("Changed price and refund terms")
    notes.append(text(policy))
    return rows, skipped, notes


def meta_for(url):
    return provenance(url, "Fertility Associates", licence="Copyright Fertility Associates. No open licence identified.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", type=group_name, choices=LAYOUT)
    parser.add_argument("--json", action="store_true")
    meta = meta_for(URL)
    try:
        args = parser.parse_args(argv)
        page = fetch_text(URL, allowed_hosts={"www.fertilityassociates.co.nz"}, timeout=22, max_bytes=700000)
        meta = meta_for(URL + "#" + LAYOUT[args.group][0])
        rows, skipped, notes = parse(page, args.group)
        meta.update(group=args.group, currency="NZD", gst="included", updated_date=None,
                    note=NOTE, conditions=notes, returned=len(rows), total=len(rows) + len(skipped),
                    skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), paging_complete=True)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Fertility Associates price list: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print("Fertility Associates", m["source_url"], "retrieved", m["retrieved_at"])
        print(NOTE)
        print(m["returned"], "of", m["total"], "rows on one page, including headings and conditions")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        previous = ""
        for row in data["results"]:
            if row["context"] != previous and row["context"] != row["cells"][0]:
                print(row["context"])
            previous = row["context"]
            print(*row["cells"], sep=" | ")
        for note in m["conditions"]:
            print(note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
