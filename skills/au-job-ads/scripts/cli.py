#!/usr/bin/env python3
"""Read Australia's Internet Vacancy Index four-digit occupation moving averages."""
import html
from html.parser import HTMLParser
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import json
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
URL = "https://www.jobsandskills.gov.au/data/internet-vacancy-index"
LICENCE = "© Commonwealth of Australia. CC BY 4.0 with exclusions."
STATES = dict(AUST="Australia", NSW="New South Wales", VIC="Victoria", QLD="Queensland",
              SA="South Australia", WA="Western Australia", TAS="Tasmania",
              NT="Northern Territory", ACT="Australian Capital Territory")
BASIS = ("Online job ads, three-month moving average ending in the selected month. "
         "Not seasonally adjusted or trended. Coding errors and online coverage vary by occupation.")
SHEET = "4 digit 3 month average"
PREFIX = "internet_vacancies_anzsco4_occupations_states_and_territories_-_"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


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


def state_code(text):
    term = plain(text)
    for code, name in STATES.items():
        if term in (code.casefold(), name.casefold()):
            return code
    raise Invalid("Use Australia or a state or territory name or abbreviation: " + ", ".join(STATES))


def matches_title(term, text):
    # Keep literal substrings, including searches that end mid-word.
    text = plain(text)
    return term in text or re.sub(r"\band\b", "&", term) in re.sub(r"\band\b", "&", text)


def require(condition, message):
    if not condition:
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


def release(page):
    PagingGuard().check(page)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page, "incomplete index")
    links = re.findall(r'<a\b[^>]*\shref="(/sites/default/files/\d{4}-\d{2}/' + PREFIX
                       + r'([a-z]+)_(20\d\d)\.xlsx)"[^>]*>', page)
    require(len(links) == 1, "expected one ANZSCO4 state workbook")
    path, month, year = links[0]
    stamp = datetime.strptime(month + year, "%B%Y").date()
    caption = "Internet Vacancies, ANZSCO4 Occupations, States and Territories - " + stamp.strftime("%B %Y")
    require(page.count(caption) == 1, "unconfirmed workbook month")
    return "https://" + HOST + path, stamp


def column(number):
    letters = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def value(cell, strings):
    raw = cell.findtext("{*}v")
    require(raw and cell.find("{*}f") is None, "missing or calculated cell")
    if cell.get("t") == "s":
        require(raw.isdecimal() and int(raw) < len(strings), "invalid string reference")
        raw = strings[int(raw)].strip()
    else:
        require(cell.get("t", "n") == "n", "unexpected cell type")
    require(raw and "\ufffd" not in raw, "damaged cell")
    return raw


def workbook(archive):
    names = archive.namelist()
    require(len(names) <= 100 and len(names) == len(set(names))
            and sum(x.file_size for x in archive.infolist()) < 80000000, "unexpected workbook size or members")
    book = ET.fromstring(archive.read("xl/workbook.xml"))
    props = book.find("{*}workbookPr")
    require(props is None or props.get("date1904", "0") in ("0", "false"), "changed date system")
    rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    paths = {}
    for name in ("Notes", SHEET):
        sheet, = [s for s in book.findall("{*}sheets/{*}sheet") if s.get("name") == name]
        require(sheet.get("state", "visible") == "visible", "hidden worksheet")
        target, = [r.get("Target", "") for r in rels if r.get("Id") == sheet.attrib[REL]]
        require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "unexpected worksheet path")
        paths[name] = "xl/" + target
    strings = ["".join(t.text or "" for t in s.iterfind(".//{*}t"))
               for s in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall("{*}si")]
    notes = ET.fromstring(archive.read(paths["Notes"]))
    text = " ".join(value(c, strings) for c in notes.iterfind(".//{*}c") if c.find("{*}v") is not None
                    and c.get("r") == "B8")
    require("three month moving average" in text and "not been trended or seasonally adjusted" in text
            and "suppressed" in text, "unconfirmed basis of figures")
    return paths[SHEET], strings


def month_column(row, strings, last_col, released, requested):
    require(len(row) >= 4 and column(len(row)) == last_col, "unexpected header width")
    require(all(c.get("r") == column(i) + "1" for i, c in enumerate(row, 1)), "shifted columns")
    headers = [value(c, strings) for c in row]
    require(headers[:3] == ["ANZSCO_CODE", "ANZSCO_TITLE", "state"], "changed header")
    dates = [date(1899, 12, 30) + timedelta(days=int(s)) for s in headers[3:]]
    require(dates[-1] == released and all(d.day == 1 for d in dates)
            and all((a + timedelta(days=32)).replace(day=1) == b
                    for a, b in zip(dates, dates[1:])), "release mismatch or missing month")
    months = [d.strftime("%Y-%m") for d in dates]
    if requested not in months:
        raise Invalid(f"Month unavailable. Use {months[0]} through {months[-1]}")
    return column(4 + months.index(requested)), months[0]


def observation(row, number, strings, field):
    require(row.get("hidden", "0") in ("0", "false"), "hidden row")
    required = {col + str(number) for col in ("A", "B", "C", field)}
    cells = [c for c in row if c.get("r") in required]
    require(len(cells) == 4 and {c.get("r") for c in cells} == required, "missing or repeated cell")
    fields = {c.get("r"): value(c, strings) for c in cells}
    code, title, state, raw = [fields[col + str(number)] for col in ("A", "B", "C", field)]
    require(state in STATES, "unknown state")
    if code == "0":
        require(title == STATES[state] + " Total", "unverified total")
    else:
        require((code == "." or re.fullmatch(r"[1-9]\d{3}", code)) and not title.endswith(" Total"),
                "unverified occupation")
    if raw == ".":
        average = None
    else:
        require(code != "." and re.fullmatch(r"\d+(?:\.\d+)?(?:[Ee][+-]?\d{1,2})?", raw)
                and (re.fullmatch(r"0(?:\.0+)?", raw) or 0.000005 <= float(raw) < 1e9), "invalid count")
        average = round(float(raw), 5)
    return dict(state=state, anzsco=code if code not in (".", "0") else None, title=title,
                is_total=code == "0", average_ads=average, suppressed=raw == ".")


def parse(blob, released, month):
    candidates, skipped = [], []
    with zipfile.ZipFile(BytesIO(blob)) as archive:
        target, strings = workbook(archive)
        last = field = None
        number = 0
        with archive.open(target) as source:
            for _, element in ET.iterparse(source):
                if element.tag.endswith("}dimension"):
                    dim = re.fullmatch(r"A1:([A-Z]+)(\d+)", element.get("ref", ""))
                    require(dim is not None, "unknown sheet dimensions")
                    last = int(dim[2])
                if not element.tag.endswith("}row"):
                    continue
                number += 1
                require(last and element.get("r") == str(number), "missing or misnumbered row")
                if number == 1:
                    field, first_month = month_column(element, strings, dim[1], released, month)
                else:
                    try:
                        candidates.append(observation(element, number, strings, field))
                    except ValueError as exc:
                        label = "unknown"
                        try:
                            label = value(element.find(f"{{*}}c[@r='B{number}']"), strings)
                        except (AttributeError, ValueError):
                            pass
                        skipped.append(f"Row {number} {label} ({exc})")
                element.clear()
        require(number == last and candidates, "truncated sheet or no readable rows")
    counts = Counter((r["state"], r["anzsco"] or r["title"]) for r in candidates)
    pairs = Counter((r["anzsco"], r["title"]) for r in candidates if not r["is_total"])
    expected = {code: title for (code, title), count in pairs.items() if code and count > len(STATES)//2}
    rows = []
    for r in candidates:
        if counts[r["state"], r["anzsco"] or r["title"]] != 1:
            skipped.append("Duplicate " + r["state"] + " " + r["title"])
        elif r["anzsco"] in expected and expected[r["anzsco"]] != r["title"]:
            skipped.append("Inconsistent title " + r["state"] + " " + r["title"])
        elif r["anzsco"] and r["title"] in expected.values() and r["anzsco"] not in expected:
            skipped.append("Inconsistent code " + r["state"] + " " + r["title"])
        else:
            rows.append(r)
    require(rows, "no distinct observations")
    if not skipped:
        reference = {(r["anzsco"], r["title"]) for r in rows if r["state"] == "AUST" and not r["is_total"]}
        for state in STATES:
            group = [r for r in rows if r["state"] == state]
            require(reference and sum(r["is_total"] for r in group) == 1 and
                    {(r["anzsco"], r["title"]) for r in group if not r["is_total"]} == reference,
                    "inconsistent state coverage")
    return rows, dict(total=number-1, earliest_data=first_month,
                      partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                      paging_complete=True)


def run(argv):
    meta = provenance(URL, "Jobs and Skills Australia", licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--occupation", help="four-digit ANZSCO, title substring or all. Omit for totals")
    parser.add_argument("--state", help="state or territory name or code, Australia or AUST, omit for all")
    parser.add_argument("--month", help="YYYY-MM ending month, default latest")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        state = state_code(args.state) if args.state is not None else None
        term = plain(args.occupation) if args.occupation is not None else None
        if term is not None and (not term or not term.isprintable()
                                 or (term.isnumeric() and not re.fullmatch(r"[1-9][0-9]{3}", args.occupation.strip()))):
            raise Invalid("Use an occupation title, four-digit ANZSCO or all")
        if args.month is not None:
            args.month = re.sub("[\u2010-\u2015\u2212]", "-", args.month)
            if not re.fullmatch(r"20\d\d-(?:0[1-9]|1[012])", args.month):
                raise Invalid("Use YYYY-MM")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=15, max_bytes=2000000,
                                            expect_json=False)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected source page redirect")
        page = body.decode("utf-8", "replace")
        url, released = release(page)
        now = datetime.now(timezone.utc)
        age = (now.year - released.year) * 12 + now.month - released.month
        require(age >= 0, "future release")
        latest = released.strftime("%Y-%m")
        month = args.month or latest
        meta.update(source_url=url, index_url=URL, latest_data=latest, month=month,
                    basis=BASIS, stale_warning="Latest month is over two calendar months behind UTC" if age > 2 else None)
        blob, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=25, max_bytes=12000000)
        if final.partition("#")[0].removesuffix("/") != url:
            raise ValueError("Unexpected workbook redirect")
        rows, details = parse(blob, released, month)
        selected = []
        for r in rows:
            if state and r["state"] != state:
                continue
            if term is None:
                match = r["is_total"]
            else:
                match = not r["is_total"] and (term == "all" or term == r["anzsco"] or matches_title(term, r["title"]))
            if match:
                selected.append(r)
        meta.update(details, returned=len(selected))
        if not selected:
            if meta["partial"]:
                raise ValueError("No match in readable rows. Partial workbook, check skipped rows")
            raise Invalid("No matching occupation. Suppressed occupations can lack codes, try a title")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, OverflowError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return error_envelope(6, f"Unverified Internet Vacancy Index data: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(m["publisher"], LICENCE, "Retrieved " + m["retrieved_at"], m["source_url"], sep="\n")
        print("First month", m["earliest_data"], "• Latest month", m["latest_data"], "• Selected", m["month"], "•", BASIS)
        print(f"{m['returned']} of {m['total']} rows in one workbook")
        if m["stale_warning"]:
            print(m["stale_warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["state"], r["anzsco"] or "", r["title"], "•",
                  "suppressed" if r["suppressed"] else r["average_ads"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
