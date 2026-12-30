#!/usr/bin/env python3
"""Canonical Python CLI for nz-plumbing-fees."""
from __future__ import annotations

import argparse
import html
import re
from datetime import datetime
from pathlib import Path
import json
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

SOURCE_URL = "https://www.pgdb.co.nz/for-industry/apply-for-registration/fees"
PUBLISHER = "Plumbers, Gasfitters and Drainlayers Board"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


# Table order carries meaning, especially for registration alone vs combined.
FEE = ["", "Fee (incl GST)"]
HEADERS = {
    "registration": [FEE, FEE],
    "renewal": [FEE, None, ["Number of licences held", "Total cost per licensing year (incl. levy)"]],
    "other": [FEE],
    "endorsement": [["Fee and audit levy (3 years)", "Amount"]],
}
SECTIONS = {
    "Fees for first-time registration": ("registration", ["another practising licence", "registered and licensed"]),
    "Fees when renewing your practising licence": ("renewal", ["levy below", "once per year"]),
    "Trainee authorisations, exemptions, overseas applications, provisional and other licences":
        ("other", ["*Payable to"]),
    "Self-certification for plumbing and drainlaying endorsement": ("endorsement", ["3-year period"]),
}
UNSAFE = re.compile(r'<(?:s|strike|del|script|style|template)\b|<[^>]*\bhidden\b|display\s*:\s*none|line-through|�', re.I)
PRICE = re.compile(r'\$(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?')


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def cells(row):
    if UNSAFE.search(html.unescape(row)) or re.search(r'\b(?:row|col)span=', row):
        return []
    found = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
    if len(found) != 2 or len(re.findall(r"<t[dh]\b", row)) != 2:
        return []
    return [text(cell) for cell in found]


def fee_row(row, levy):
    label, fee = cells(row)
    if levy and not fee:
        label, fee = label.rsplit(" ", 1)
        if not label.endswith(" component"):
            raise ValueError
    if not label or "$" in label:
        raise ValueError
    if fee != "Full cost recovery":
        raw = fee.removeprefix("Full cost recovery Initial fee: ")
        amount, _, unit = raw.partition(" ")
        if not PRICE.fullmatch(amount) or (unit and not re.fullmatch(r"\(+per [^$()]+\)", unit)):
            raise ValueError
    return dict(label=label, fee=fee)


def parse_table(table, header, name, meta, withdrawn):
    rows = re.findall(r"(<tr\b[^>]*>.*?</tr>)", table, re.S)
    if len(rows) != len(re.findall(r"<tr\b", table)) or not rows:
        raise ValueError(f"{name} incomplete")
    if header and cells(rows.pop(0)) != header:
        raise ValueError(f"{name} changed columns")
    meta["total"] += len(rows)
    structure = re.sub(r"<tr\b.*?</tr>", "", table, flags=re.S)
    if withdrawn or UNSAFE.search(structure):
        meta["skipped"].extend(f"{name} data row {i} hidden" for i in range(1, len(rows) + 1))
        meta["warnings"].append(f"{name} hidden. Check the current schedule.")
        return dict(columns=header, rows=[])
    parsed = []
    for index, row in enumerate(rows, 1):
        try:
            item = fee_row(row, header is None)
        except ValueError:
            # Identify the fee even when its amount is unreadable.
            first = re.match(r"(<tr\b[^>]*>\s*<td\b[^>]*>.*?</td>)", row, re.S)
            label = text(first[1]).split("$")[0].strip() if first and not UNSAFE.search(html.unescape(first[1])) else ""
            suffix = f" ({label})" if label else ""
            meta["skipped"].append(f"{name} data row {index}{suffix}")
            continue
        if item["fee"].count("(") != item["fee"].count(")"):
            meta["warnings"].append(f"{item['label']} has unbalanced brackets. Verify the unit with PGDB.")
        parsed.append(item)
    labels = [r["label"] for r in parsed]
    required = {
        "registration table 1": {"Registration"},
        "registration table 2": {"Registration", "Disciplinary and prosecution levy",
                                 "Annual practising licence fee (for that licensing year)", "TOTAL"},
        "renewal table 2": {"Disciplinary and prosecution levy", "Discipline component", "Prosecution component"},
        "endorsement table 1": {"Endorsement application fee", "Audit levy", "TOTAL"},
    }
    for missing in sorted(required.get(name, set()).difference(labels)):
        meta["warnings"].append(f"{name} missing {missing}. Amount unknown.")
    if len(labels) != len(set(labels)):
        meta["warnings"].append(f"Repeated labels in {name}. Check each amount at source.")
    if not rows:
        raise ValueError(f"{name} empty")
    return dict(columns=header, rows=parsed)


def schedule_notes(part, section, meta):
    """Read the Board's visible payment paragraph and levy explanation outside the tables."""
    if section not in (None, "registration", "renewal") or UNSAFE.search(html.unescape(part)):
        return
    paragraphs = [text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", part, re.S)]
    for heading, note in zip(paragraphs, paragraphs[1:]):
        if heading == "Payment" and "payment" in note.casefold():
            meta["payment"] = note.replace(" .", ".")
    if "What is the disciplinary and prosecution levy?" in text(part):
        for intro, listing in re.findall(r"<p\b[^>]*>(.*?)</p>(?:\s*<ul\b[^>]*>(.*?)</ul>)?", part, re.S):
            bullets = re.findall(r"<li\b[^>]*>(.*?)</li>", listing, re.S)
            if "The levy covers" in text(intro) and bullets:
                meta["levy_explanation"] = " ".join([text(intro), *map(text, bullets)])


def parse(page, section, meta):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    if (re.search(r"""<link\b[^>]*\brel\s*=\s*['"]?next\b""", page, re.I)
            or re.search(r"""load more|next page|\brel\s*=\s*['"]?next\b""", main, re.I)):
        raise ValueError("Check for paging")
    paragraph, = [p for p in re.findall(r"<p\b[^>]*>.*?</p>", main, re.S)
                  if "effective from" in text(p).lower()]
    if UNSAFE.search(html.unescape(paragraph)):
        raise ValueError("Check effective date")
    date, = re.findall(r"^The fees listed here are effective from (\d+ \w+ \d{4})\.$", text(paragraph))
    effective = datetime.strptime(date, "%d %B %Y").date()
    age = (nztime.now().date() - effective).days
    if age < 0:
        raise ValueError("Schedule not yet effective")
    meta.update(latest_data=effective.isoformat(), currency="NZD", total=0, skipped=[], warnings=[])
    if age > 365:
        meta["warnings"].append("Schedule over a year old. Verify before relying on fees.")
    results, seen = [], set()
    for opening, part in re.findall(r"(<section\b[^>]*>)(.*?)</section>", main, re.S):
        if "<table" not in part:
            schedule_notes(opening + part, section, meta)
            continue
        heading, = re.findall(r"<h2\b[^>]*>(.*?)</h2>", part, re.S)
        title = text(heading)
        key, required = SECTIONS[title]
        if key in seen or part.count("<table") != len(HEADERS[key]):
            raise ValueError("Changed table grouping")
        seen.add(key)
        if section and section != key:
            continue
        withdrawn = bool(UNSAFE.search(opening))
        blocks, notes = [], []
        pieces = re.split(r"(<table\b.*?</table>)", part, flags=re.S)
        if len(pieces) != 2 * len(HEADERS[key]) + 1:
            raise ValueError(f"{key} tables incomplete")
        for i, piece in enumerate(pieces):
            if i % 2:
                name = f"{key} table {i // 2 + 1}"
                blocks.append(parse_table(piece, HEADERS[key][i // 2], name, meta, withdrawn))
            else:
                if UNSAFE.search(html.unescape(piece)):
                    raise ValueError(f"Check changed notes in {key}")
                for para in re.findall(r"<p\b[^>]*>(.*?)</p>", piece, re.S):
                    if text(para):
                        notes.append(text(para))
                        blocks.append(dict(note=text(para)))
        if withdrawn:
            continue
        if key == "renewal":
            card = [n for n in notes if "physical copy" in n and "licence card" in n]
            if len(card) != 1 or len(PRICE.findall(card[0])) != 1:
                meta["warnings"].append("Physical licence card charge unknown. Verify with PGDB.")
        if any(phrase not in " ".join(notes) for phrase in required):
            raise ValueError(f"Check changed conditions in {key}")
        results.append(dict(section=key, title=title, blocks=blocks))
    if seen != set(HEADERS) or main.count("<table") != sum(map(len, HEADERS.values())):
        raise ValueError("Check schedule sections")
    skipped = len(meta["skipped"])
    if skipped == meta["total"]:
        raise ValueError("No verifiable fees")
    meta.update(returned=meta["total"] - skipped, skipped_count=skipped, paging_complete=True,
                partial=bool(skipped or meta["warnings"]))
    return result_envelope(results, meta)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", type=plain, choices=HEADERS)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER)
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(SOURCE_URL, allowed_hosts={"www.pgdb.co.nz"})
        if final.partition("#")[0].removesuffix("/") != SOURCE_URL:
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        return parse(page, args.section, provenance(SOURCE_URL, PUBLISHER))
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify PGDB schedule ({exc})", meta)


def main(argv):
    result = lookup(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE_URL, file=sys.stderr)
    else:
        print(PUBLISHER, SOURCE_URL)
        print("NZD effective", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "selected fee rows on one page")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], *m["warnings"])
        if "payment" in m:
            print(m["payment"])
        if "levy_explanation" in m:
            print(m["levy_explanation"])
        for section in result["results"]:
            print(section["title"])
            for block in section["blocks"]:
                if "note" in block:
                    print(block["note"])
                    continue
                if block["columns"]:
                    print(" | ".join(block["columns"]))
                for row in block["rows"]:
                    print(row["label"], "|", row["fee"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
