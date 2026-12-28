#!/usr/bin/env python3
"""Read the employer and corporate group tables in WGEA's report appendix."""
import argparse
from datetime import date, datetime, timezone
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
import re
import sys
import unicodedata
import html
import xml.etree.ElementTree as ET
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.wgea.gov.au"
INDEX = "https://www.wgea.gov.au/publications/employer-gender-pay-gaps-report"
EXPLORER = "https://www.wgea.gov.au/data-explorer/"
CREDIT = "© Commonwealth of Australia, CC BY 4.0 with exclusions"
BASIS = ("Annualised full-time equivalent pay. Positive gaps favour men, negative gaps favour women. "
         "These are whole-workforce measures. Employer and group workforces may overlap. "
         "Blank values are unknown. Public sector and private reporting timelines differ.")
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
TABS = {"employer": "2. Employers", "group": "3. Corporate groups"}
LABELS = ["Average total remuneration", "Average base salary", "Median total remuneration", "Median base salary"]
BANDS = ["Total workforce", "Upper quartile", "Upper-middle quartile", "Lower-middle quartile", "Lower quartile"]
METRICS = [label.lower().replace(" ", "_") for label in LABELS]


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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def release(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    path, = re.findall(r'href="(/sites/default/files/documents/Employer-Gender-Pay-Gaps-Spreadsheet'
                       r'(?:[_-][0-9-]+)?\.xlsx)"', page)
    stamp, = re.findall(r'<time datetime="(20\d\d-\d\d-\d\d)T\d\d:\d\d:\d\dZ"', page)
    period, = re.findall(r">Download the (20\d\d-\d\d) Employer Gender Pay Gaps Report</h2>", page)
    published = date.fromisoformat(stamp)
    start = int(period[:4])
    require("</html>" in page and published <= today and published.year in (start+1, start+2)
            and int(period[-2:]) == (start+1) % 100, "inconsistent publication or reporting year")
    return "https://" + HOST + path, published, [period, f"{start-1}-{start%100:02d}"]


def entries(row, strings, formats, columns, gaps="", bands=""):
    n = row.attrib["r"]
    require(row.get("hidden", "0") in ("0", "false"), "hidden row")
    values = {}
    for c in row.findall("{*}c"):
        address = re.fullmatch(r"([A-Z]+)" + re.escape(n), c.get("r", ""))
        require(address, "inconsistent address")
        col = address[1]
        if len(col) > 1 or col not in columns:
            continue
        require(col not in values and c.find("{*}f") is None, "duplicate or formula")
        value = c.findtext("{*}v", "")
        if c.get("t") == "s":
            require(value.isdecimal() and int(value) < len(strings), "unknown string")
            value = strings[int(value)]
            require(col not in gaps + bands or not value, "unexpected text percentage")
        else:
            require(c.get("t", "n") == "n", "unexpected cell type")
        require("\ufffd" not in value, "damaged cell")
        if col in gaps:
            require(c.get("s") in formats["gap"], "changed percentage format")
            if value:
                require(re.fullmatch(r"-?\d+(?:\.\d+)?(?:E[+-]?\d+)?", value), "invalid number")
                pct = float(value)*100
                require(isfinite(pct) and pct <= 100 and abs(round(pct, 1)-pct) < 1e-8, "invalid gap")
                value = round(pct, 1)
            else:
                value = None
        elif col in bands:
            if col in bands[:5]:
                require(c.get("s") in formats["share"], "changed workforce percentage format")
                if value:
                    pct = float(value) * 100
                    require(0 <= pct <= 100 and abs(round(pct)-pct) < 1e-8, "invalid workforce percentage")
                    value = round(pct)
            else:
                require(c.get("s") in formats["aud"], "changed dollar format")
                if value:
                    require(value.isdecimal(), "invalid remuneration")
                    value = int(value)
            if value == "":
                value = None
        else:
            value = " ".join(value.split())
        values[col] = value
    return [values[c] for c in columns]


def table(sheet, kind, strings, formats, periods):
    employer = kind == "employer"
    info = "ABCDEF" if employer else "ABC"
    gaps = "GHIJKLMN" if employer else "DEFGHIJK"
    bands = "OPQRSTUVWX" if employer else "LMNOPQRSTU"
    limit = re.fullmatch("A1:" + ("X" if employer else "U") + r"(\d+)", sheet.find("{*}dimension").attrib["ref"])
    require(limit and 5 <= int(limit[1]) <= 50000, "unexpected table dimensions")
    last = int(limit[1])
    require(not any(c.get("hidden") in ("true", "1") for c in sheet.findall("{*}cols/{*}col")), "hidden columns")
    rows = sheet.findall("{*}sheetData/{*}row")
    index = {int(r.attrib["r"]): r for r in rows}
    require(len(index) == len(rows) and last-1 <= max(index) <= last, "duplicate coordinates or truncated table")
    title = entries(index[3], strings, formats, "A"+gaps[0]+gaps[4])
    require(title == [f"Results based on {periods[0]} WGEA Gender Equality Reporting", *periods], "wrong years")
    labels = (["Employer name", "Employer ABN", "Sector", "Industry (ANZSIC Division)", "Industry (ANZSIC Class)"]
              if employer else ["Corporate group name", "Sector"])
    expected = labels + ["Employer size range (# employees)"] + [s + " GPG (%)" for s in LABELS]*2
    require(entries(index[4], strings, formats, info+gaps) == expected, "changed pay gap headers")
    expected_bands = [b + " % women" for b in BANDS]
    expected_bands.extend(b + " - average total remuneration ($)" for b in BANDS)
    if employer:
        expected_bands[-5] += "*"
    groups, skipped, warnings = {}, [], []
    try:
        require(entries(index[4], strings, formats, bands) == expected_bands, "changed workforce headers")
    except (ValueError, KeyError) as exc:
        warnings.append(f"{kind} worksheet ({exc})")
        bands = ""
    for n in range(5, last+1):
        where = f"{kind} row {n}"
        try:
            values = entries(index[n], strings, formats, info+gaps, gaps)
            name, abn, sector = (values[:3] if employer else (values[0], None, values[1]))
            require(name and sector in ("Public", "Private"), "invalid name or sector")
            require(not employer or re.fullmatch("[0-9]{11}", abn), "invalid employer ABN")
            size = values[len(info)-1]
            require(re.fullmatch(r"<\d+|\d+-\d+|\d+\+", size), "invalid size range")
            data = values[len(info):]
            measures = {periods[0]: dict(zip(METRICS, data[:4])), periods[1]: dict(zip(METRICS, data[4:]))}
            item = dict(kind=kind, name=name, abn=abn, sector=sector, employee_range=size, gaps_pct=measures)
            if employer:
                item.update(industry_division=values[3] or None, industry_class=values[4] or None)
            workforce = None
            if bands:
                try:
                    stats = entries(index[n], strings, formats, bands, bands=bands)
                    workforce = {
                        band: dict(women_pct=share, average_total_remuneration_aud=pay)
                        for band, share, pay in zip(BANDS, stats[:5], stats[5:])
                    }
                except (ValueError, KeyError) as exc:
                    warnings.append(f"{where} {name} ({exc})")
            groups.setdefault(abn or name.casefold(), []).append((n, item, workforce))
        except (ValueError, KeyError) as exc:
            try:
                where += " " + entries(index[n], strings, formats, "A")[0]
            except (ValueError, KeyError):
                pass  # The worksheet and row number still identify a damaged name.
            skipped.append(f"{where} ({exc})")
    valid = []
    for matches in groups.values():
        _, first, workforce = matches[0]
        if all(r == first for _, r, _ in matches):
            numbers = [n for n, _, _ in matches]
            if any(w != workforce for _, _, w in matches):
                warnings.append(f"{kind} rows {numbers} {first['name']} (conflicting workforce figures)")
                workforce = None
            valid.append(dict(first, workforce=workforce, source_rows=numbers))
        else:
            skipped.extend(f"{kind} row {n} {r['name']} (conflicting rows)" for n, r, _ in matches)
    require(any(v is not None for r in valid for v in r["gaps_pct"][periods[0]].values()),
            f"no current {kind} figures")
    return valid, skipped, warnings


def parse(blob, periods):
    results, skipped, warnings = [], [], []
    with zipfile.ZipFile(BytesIO(blob)) as archive:
        files = archive.infolist()
        require(len(files) < 200 and len(set(archive.namelist())) == len(files)
                and sum(item.file_size for item in files) <= 50000000, "unexpected workbook members")

        def xml(path):
            return ET.fromstring(archive.read("xl/" + path))

        book = xml("workbook.xml")
        rels = xml("_rels/workbook.xml.rels")
        styles = xml("styles.xml")
        pct = {f.get("numFmtId") for f in styles.findall("{*}numFmts/{*}numFmt") if f.get("formatCode") == "0.0%"}
        aud = {f.get("numFmtId") for f in styles.findall("{*}numFmts/{*}numFmt") if f.get("formatCode") == '"$"#,##0'}
        formats = {key: {str(i) for i, f in enumerate(styles.find("{*}cellXfs")) if f.get("numFmtId") in ids}
                   for key, ids in (("gap", pct), ("share", {"9"}), ("aud", aud))}
        strings = ["".join(t.text or "" for t in s.iterfind(".//{*}t"))
                   for s in xml("sharedStrings.xml").findall("{*}si")]
        for kind, tab in TABS.items():
            ref, = [s for s in book.findall("{*}sheets/{*}sheet") if s.get("name", "").strip() == tab]
            require(ref.get("state", "visible") == "visible", "hidden worksheet")
            path, = [r.attrib["Target"] for r in rels if r.get("Id") == ref.attrib[REL]]
            require(re.fullmatch(r"worksheets/sheet\d+\.xml", path), "invalid worksheet link")
            rows, errors, notices = table(xml(path), kind, strings, formats, periods)
            results.extend(rows)
            skipped.extend(errors)
            warnings.extend(notices)
    repeated = sum(len(r["source_rows"])-1 for r in results)
    return results, dict(total=len(results)+len(skipped)+repeated, repeated_rows=repeated,
                         partial=bool(skipped or warnings), workforce_warnings=warnings,
                         skipped=skipped, skipped_count=len(skipped), paging_complete=True)


def download(url, timeout, limit):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=timeout, max_bytes=limit,
                                        expect_json=False)
    require(final == url, "Redirect changed WGEA report or worksheet")
    return body


def run(argv):
    meta = provenance(INDEX, "Workplace Gender Equality Agency", licence=CREDIT)
    parser = Parser(description=__doc__, allow_abbrev=False)
    search = parser.add_mutually_exclusive_group()
    search.add_argument("--name", help="reporting name substring, both employers and groups")
    search.add_argument("--abn", help="exact 11-digit employer ABN")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.name) if args.name is not None else None
        if term is not None and (not term or not term.isprintable()):
            raise Invalid("Enter a reporting name")
        if args.abn is not None:
            args.abn = "".join(args.abn.split())
            if not re.fullmatch("[0-9]{11}", args.abn):
                raise Invalid("Enter an 11-digit employer ABN")
        page = download(INDEX, 15, 2000000).decode("utf-8")
        today = datetime.now(timezone.utc).date()
        url, published, periods = release(page, today)
        age = (today.year-published.year)*12 + today.month-published.month
        meta.update(source_url=url, report_url=INDEX, data_explorer=EXPLORER, published=published.isoformat(),
                    latest_data=periods[0], reporting_years=periods, basis=BASIS,
                    stale_warning="Report over 15 months old" if age > 15 else None)
        blob = download(url, 25, 8000000)
        rows, details = parse(blob, periods)
        selected = [r for r in rows if (not args.abn or r["abn"] == args.abn)
                    and (not term or term in plain(r["name"]))]
        meta.update(details, returned=len(selected))
        if not selected and meta["skipped_count"]:
            return error_envelope(6, "No verified match in partial workbook", meta)
        if not selected:
            raise Invalid("No matching reporting name or employer ABN. Trading names may differ")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, ET.ParseError, OverflowError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error) as exc:
        return error_envelope(6, f"Unverified WGEA data: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(m["publisher"], CREDIT, m["source_url"], EXPLORER, sep="\n")
        print("Published", m["published"], "• Retrieved", m["retrieved_at"])
        print(BASIS)
        print(m["returned"], "results from", m["total"], "source rows,", m["repeated_rows"], "repeated")
        if m["stale_warning"]:
            print(m["stale_warning"])
        if m["skipped_count"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["workforce_warnings"]:
            print("Partial. Workforce unavailable for", *m["workforce_warnings"])
        print("Reporting year |", " | ".join(LABELS))
        for r in data["results"]:
            print(r["kind"], r["name"], r["abn"] or "", r["sector"], r["employee_range"], "employees, rows",
                  *r["source_rows"])
            if r["kind"] == "employer":
                print("ANZSIC", r["industry_division"] or "unknown", r["industry_class"] or "unknown", sep=" | ")
            for year, values in r["gaps_pct"].items():
                print(year, *("unknown" if x is None else f"{x:.1f}%" for x in values.values()), sep=" | ")
            if r["workforce"] is None:
                print("Workforce figures unavailable")
                continue
            print(m["latest_data"], "women (%) | average total remuneration (AUD, nearest thousand)")
            for band, stats in r["workforce"].items():
                print(band, *("unknown" if x is None else x for x in stats.values()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
