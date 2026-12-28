#!/usr/bin/env python3
"""Read national occupation projections from Jobs and Skills Australia."""
import html
from html.parser import HTMLParser
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timezone
from io import BytesIO
import json
from math import isclose, isfinite
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.jobsandskills.gov.au"
INDEX = "https://www.jobsandskills.gov.au/data/employment-projections"
TABS = {"ANZSCO": "Table_6 Occupation Unit Group", "OSCA": "Table_9 OSCA Unit Group"}
MAJOR_TABS = {"ANZSCO": "Table_2 Major Occupation", "OSCA": "Table_7 OSCA Major Occupation"}
BASIS = ("Australia, thousands of employed people. Changes from baseline, percentages in percent. "
         "Victoria University model for Jobs and Skills Australia. Indicative only. The model excludes generative AI and other emerging technology impacts. "
         "Groups at different levels overlap. Do not sum them.")
COLUMNS = "ABCDEFGHIJKL"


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


def matches_title(term, text):
    # Keep literal substrings, including searches that end mid-word.
    text = plain(text)
    return term in text or re.sub(r"\band\b", "&", term) in re.sub(r"\band\b", "&", text)


def require(ok, message):
    if not ok:
        raise ValueError(message)


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(key == "rel" and value and "next" in value.casefold().split() for key, value in attrs):
            raise ValueError("Unexpected pagination")

    def check(self, page):
        try:
            self.feed(page)
            self.close()
        except AssertionError as exc:
            raise ValueError("Malformed HTML declaration") from exc


def discover(page, today):
    PagingGuard().check(page)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    matches = re.findall(r'href="(/sites/default/files/(20\d\d-\d\d)/JSA%20Detailed%20Employment%20'
                         r'Projections%20-%20(20\d\d)%20to%20(20\d\d)(?:_\d+)?\.xlsx)"', page)
    require(len(matches) == 1 and "</html>" in page, "missing or ambiguous projections workbook")
    path, edition, start, end = matches[0]
    published = datetime.strptime(edition, "%Y-%m").date()
    require(published <= today and int(end) == int(start) + 10 and int(start) <= published.year,
            "inconsistent release dates")
    return "https://" + HOST + path, int(start)


def sheet_data(blob, tab):
    with zipfile.ZipFile(BytesIO(blob)) as archive:
        files = archive.infolist()
        require(len(files) < 200 and len(set(archive.namelist())) == len(files)
                and sum(item.file_size for item in files) <= 30000000, "unexpected workbook members")
        book = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        sheet, = [s for s in book.findall("{*}sheets/{*}sheet") if s.get("name") == tab]
        require(sheet.get("state", "visible") == "visible", "hidden sheet")
        rel = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
        target, = [r.get("Target", "") for r in rels if r.get("Id") == rel]
        require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "unknown worksheet target")
        strings = ["".join(t.text or "" for t in s.iterfind(".//{*}t"))
                   for s in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall("{*}si")]
        return ET.fromstring(archive.read("xl/" + target)), strings


def read_cells(row, strings, columns=COLUMNS):
    num = row.attrib["r"]
    require(row.get("hidden", "0") in ("false", "0"), "hidden row")
    values = {}
    for c in row.findall("{*}c"):
        address = re.fullmatch(r"([A-Z]+)" + re.escape(num), c.get("r", ""))
        require(address and address[1] not in values, "ambiguous cell reference")
        col = address[1]
        if col not in columns or len(col) > 1:
            continue
        require(c.find("{*}f") is None, "uncertain formula")
        raw = c.findtext("{*}v", "")
        if c.get("t") == "s":
            require(raw.isdecimal() and int(raw) < len(strings), "invalid string reference")
            raw = strings[int(raw)]
        else:
            require(c.get("t", "n") == "n" or (c.get("t") == "e" and raw == "#DIV/0!"), "invalid type")
        require("\ufffd" not in raw, "damaged cell")
        values[col] = " ".join(raw.split())
    return values


def number(raw):
    require(re.fullmatch(r"-?\d+(?:\.\d+)?(?:E[+-]?\d+)?", raw), "invalid number")
    value = float(raw)
    require(isfinite(value), "invalid number")
    return value


def observation(cells):
    level, nfd, code, name, skill = [cells[c] for c in "ABCDE"]
    require(re.fullmatch(r"[1-9]\d{0,3}", code) and str(len(code)) == level and name, "invalid occupation")
    require(nfd == ("Y" if code.endswith("0") else "N"), "inconsistent NFD marker")
    require(skill in ("1", "2", "3", "4", "5") if level == "4" else skill == "-", "invalid skill level")
    return dict(code=code, occupation=name, digits=int(level), not_further_defined=nfd == "Y",
                skill_level=int(skill) if skill != "-" else None, is_total=False,
                **figures(cells, "FGHIJKL"))


def figures(cells, columns):
    base, mid, end, change5, pct5, change10, pct10 = columns
    baseline, five, ten, delta5, delta10 = [number(cells[c]) for c in (base, mid, end, change5, change10)]
    require(0 <= min(baseline, five, ten) and max(baseline, five, ten) < 100000, "invalid employment level")

    def change(projected, delta, raw):
        require(isclose(projected - baseline, delta, abs_tol=1e-8), "inconsistent change")
        if baseline == 0:
            require(raw == "#DIV/0!", "unverified change from zero")
            return None
        fraction = number(raw)
        require(isclose(delta / baseline, fraction, abs_tol=1e-8), "inconsistent percentage")
        return round(fraction * 100, 4)

    return dict(baseline_thousands=round(baseline, 6),
                five_year_thousands=round(five, 6), ten_year_thousands=round(ten, 6),
                five_year_change_thousands=round(delta5, 6), ten_year_change_thousands=round(delta10, 6),
                five_year_change_pct=change(five, delta5, cells[pct5]),
                ten_year_change_pct=change(ten, delta10, cells[pct10]))


def parse(blob, classification, year, total=False):
    sheet, strings = sheet_data(blob, (MAJOR_TABS if total else TABS)[classification])
    require(not any(c.get("hidden") in ("true", "1") for c in sheet.findall("{*}cols/{*}col")), "hidden columns")
    rows = sheet.findall("{*}sheetData/{*}row")
    index = {int(r.attrib["r"]): r for r in rows}
    require(len(index) == len(rows), "duplicate row coordinates")
    title = read_cells(index[6], strings)["A"]
    periods = [f"Feb {year+i} ('000)" for i in (0, 5, 10)] + ["Level ('000)", "%", "Level ('000)", "%"]
    if total:
        require(title.endswith(f"Major Occupation Group ({classification} 1-digit level), Persons, Australia"),
                "wrong major occupation classification")
        headers = read_cells(index[8], strings, "ABCDEFGHIJKLM")
        require([headers[c] for c in "ABCDEFGJL"] ==
                ["Occupation Level", "Occupation Code", "Occupation", "Baseline", "Projected", "Projected",
                 "Share of Total Employment", "5-Year Change", "10-Year Change"], "changed total columns")
        dates = read_cells(index[9], strings, "ABCDEFGHIJKLM")
        require([dates[c] for c in "DEFJKLM"] == periods, "wrong total dates, units or measure")
        cells = read_cells(index[18], strings, "ABCDEFGHIJKLM")
        require(not cells.get("A") and not cells.get("B") and cells["C"] == "Total"
                and all(number(cells[c]) == 1 for c in "GHI"), "unverified employment total")
        row = dict(code=None, occupation=cells["C"], digits=None, not_further_defined=False,
                   skill_level=None, is_total=True, **figures(cells, "DEFJKLM"))
        return [row], dict(total=1, partial=False, skipped=[], skipped_count=0, paging_complete=True)
    require(title.endswith(f"Occupation Unit Group ({classification} 4-digit level), Persons, Australia"),
            "wrong occupation classification")
    headers = read_cells(index[8], strings)
    require([headers[c] for c in "ABCDEFGHIK"] == ["Occupation Level", "NFD Indicator", classification + " Code",
            "Occupation", "Skill level 1", "Baseline", "Projected", "Projected", "5-Year Change", "10-Year Change"],
            "changed columns")
    dates = read_cells(index[9], strings)
    require([dates[c] for c in "FGHIJKL"] == periods, "wrong dates, units or measure")
    note_ids = {str(i) for i, t in enumerate(strings) if t.startswith("1. Skill levels are determined")}
    notes = [n for n, r in index.items() if n > 9
             and r.findtext("{*}c[@r='A%d'][@t='s']/{*}v" % n) in note_ids]
    require(len(notes) == 1 and 10 <= notes[0] < 10000, "missing sheet end note")
    last = notes[0] - 1
    if classification == "ANZSCO" and last in index and index[last].find(".//{*}v") is None:
        last -= 1
    candidates, skipped = [], []
    for n in range(10, last+1):
        try:
            candidates.append(observation(read_cells(index[n], strings)))
        except (ValueError, KeyError) as exc:
            name = f"Row {n}"
            try:
                label = read_cells(index[n], strings, "CD")
                name += " " + label.get("C", "") + " " + label.get("D", "")
            except (ValueError, KeyError):
                pass
            skipped.append(f"{name} ({exc})")
    counts = Counter(r["code"] for r in candidates)
    valid = []
    for row in candidates:
        if counts[row["code"]] == 1:
            valid.append(row)
        else:
            skipped.append("Duplicate " + row["code"] + " " + row["occupation"])
    require(valid, "no verified occupations")
    return valid, dict(total=last-9, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                       paging_complete=True)


LICENCE = "© Commonwealth of Australia, CC BY 4.0 except as noted by Jobs and Skills Australia"


def run(argv):
    meta = provenance(INDEX, "Jobs and Skills Australia", licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("classification", choices=list(TABS), type=str.upper)
    parser.add_argument("--occupation", help="1 to 4 digit code, part of a title or total, omit for all occupations")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.occupation) if args.occupation is not None else None
        total = term == "total"
        if term is not None and (not term or not term.isprintable()
                                 or (term.isnumeric() and not re.fullmatch(r"[1-9][0-9]{0,3}", args.occupation.strip()))):
            raise Invalid("Use an occupation title or a code of one to four digits")
        body, _, final = nzfetch.fetch_bytes(INDEX, allowed_hosts={HOST}, timeout=15, max_bytes=2000000,
                                            expect_json=False)
        if final.partition("#")[0].removesuffix("/") != INDEX.removesuffix("/"):
            raise ValueError("Unexpected source page redirect")
        page = body.decode("utf-8", "replace")
        today = datetime.now(timezone.utc).date()
        url, year = discover(page, today)
        age = (today.year - year) * 12 + today.month - 2
        require(age >= 0, "future baseline")
        meta.update(source_url=url, index_url=INDEX, latest_data=f"{year}-02",
                    projected_months=[f"{year+5}-02", f"{year+10}-02"], basis=BASIS,
                    classification=args.classification, worksheet=(MAJOR_TABS if total else TABS)[args.classification],
                    stale_warning="Baseline over 18 months old" if age > 18 else None)
        blob, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=25, max_bytes=5000000)
        if final.partition("#")[0].removesuffix("/") != url:
            raise ValueError("Unexpected workbook redirect")
        rows, details = parse(blob, args.classification, year, total)
        selected = [r for r in rows if term is None or
                    (term == r["code"] if term.isnumeric() else matches_title(term, r["occupation"]))]
        meta.update(details, returned=len(selected))
        if not selected:
            if meta["partial"]:
                raise ValueError("No verified match. Check skipped rows")
            raise Invalid("No matching occupation for this classification")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, OverflowError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return error_envelope(6, f"Unverified employment projections: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(m["publisher"], LICENCE, "Retrieved " + m["retrieved_at"], m["source_url"], sep="\n")
        print(m["classification"], BASIS)
        print(f"{m['returned']} of {m['total']} rows in one sheet")
        if m["stale_warning"]:
            print(m["stale_warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        print("Code | Occupation | Skill level |", m["latest_data"], "|", " | ".join(m["projected_months"]),
              "| 5yr change (%) | 10yr change (%)")
        for r in data["results"]:
            changes = []
            for horizon in ("five", "ten"):
                pct = r[horizon + "_year_change_pct"]
                changes.append(f"{r[horizon + '_year_change_thousands']} ({'unknown' if pct is None else str(pct)+'%'})")
            print(r["code"] or "-", r["occupation"] + (" [NFD]" if r["not_further_defined"] else ""),
                  r["skill_level"] or "-", r["baseline_thousands"], r["five_year_thousands"],
                  r["ten_year_thousands"], *changes, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
