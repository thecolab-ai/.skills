#!/usr/bin/env python3
"""Read the NZ Health Practitioners Disciplinary Tribunal annual table."""
import html, re, unicodedata
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.hpdt.org.nz"
URL = "https://www.hpdt.org.nz/Statistics/Annual-Statistics"
OWNER = "New Zealand Health Practitioners Disciplinary Tribunal"
HEADERS = ["Year", "Profession", "Charges Received", "Number of Professional Misconduct",
           "Number of Conviction", "Guilty - Professional Misconduct", "Guilty - Conviction",
           "Not Guilty", "Not Guilty-On appeal", "Withdrawn", "Struck Out", "Stayed", "Not Completed"]
NOTE = ("Source counts as printed. Blanks are unknown. Columns may not reconcile. "
        "Latest year may be partial, earlier outcomes may change and revision time is unknown.")
# rel can contain several space-separated link types.
NEXT_LINK = re.compile(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=[\s"'>])""", re.I)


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


def require(condition):
    if not condition:
        raise ValueError("Unexpected annual statistics")


def elements(tag, body):
    pattern = re.compile(rf"<{tag}\b[^>]*>(.*?)</{tag}>", re.S)
    values = pattern.findall(body)
    require(values and len(values) == body.count("<" + tag) and not pattern.sub("", body).strip())
    return values


def cells(tag, row, *, numeric_from=None):
    values = [" ".join(html.unescape(value).split()) for value in elements(tag, row)]
    # Numeric cells are checked separately so a bad count does not erase the row identity.
    require(not any("<" in value or "\ufffd" in value for value in values[:numeric_from]))
    return values


def profession_key(value):
    name = plain(value)
    if name == "midwives":
        return "midwife"
    if name.removesuffix("s") == "medical laboratory scientists and technologist":
        return "medical laboratory scientist and technologist"
    return name.removesuffix("s") or name


def parse(page, current_year, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    visible = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    require(not re.search(r"\b(?:under maintenance|service unavailable|temporarily (?:offline|unavailable)|unable to load)\b",
                          " ".join(html.unescape(re.sub(r"<[^>]*>", " ", visible)).split()), re.I))
    require(page.rstrip().endswith("</html>") and page.count("<h1>Annual Statistics</h1>") == 1)
    require(not (NEXT_LINK.search(page) or re.search(r'pagination|pgrBottom|[?&]page=', page, re.I)))
    require(page.count("<table") == page.count("</table>") == 2)
    main, footer = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    head, = re.findall(r"<thead>(.*?)</thead>", main, re.S)
    header, = elements("tr", head)
    require(cells("th", header) == HEADERS)
    body, = re.findall(r"<tbody>(.*?)</tbody>", main, re.S)
    candidates, years = [], set()
    frequencies = Counter()
    received = 0
    unknown_charge = False
    for pos, tr in enumerate(elements("tr", body), 1):
        description = f"Row {pos} " + " ".join(html.unescape(re.sub("<[^>]+>", " ", tr)).split())[:80]
        try:
            values = cells("td", tr, numeric_from=2)
            year, profession = values[:2]
            # A damaged count still leaves a competing year/profession pair.
            key = (year, profession_key(profession))
            frequencies[key] += 1
            if re.fullmatch(r"20[0-9]{2}", year):
                years.add(int(year))
            require(len(values) == len(HEADERS))
            require(re.fullmatch(r"[0-9]+", values[2]) or (not year and not values[2]))
            received += int(values[2] or 0)
        except ValueError:
            unknown_charge = True
            skipped.append(description)
            continue
        try:
            require(not year or re.fullmatch(r"20[0-9]{2}", year))
            require(plain(profession) and all(re.fullmatch(r"[0-9]*", v) for v in values[3:]))
            counts = {k: int(v) if v else None for k, v in zip(HEADERS[2:], values[2:])}
        except ValueError:
            skipped.append(description)
            continue
        candidates.append((key, dict(year=year or None, profession=profession, counts=counts)))
    rows = []
    for key, row in candidates:
        if frequencies[key] > 1:
            skipped.append(f"Duplicate {row['year'] or 'undated'} {row['profession']}")
        else:
            rows.append(row)
    require(any(r["year"] for r in rows))
    require(years and years == set(range(2004, max(years) + 1)) and max(years) <= current_year)
    # The footer has one fewer numeric column. Check only its first count.
    totals, = re.findall(r"<tbody>(.*?)</tbody>", footer, re.S)
    line, = elements("tr", totals)
    fields = cells("td", line)
    require(len(fields) == 11 and fields[0] == "Total" and fields[1].isdigit())
    total = int(fields[1])
    require(received <= total if unknown_charge else received == total)
    return rows, str(max(years))


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=600_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", help="Four-digit year")
    parser.add_argument("--profession", help="Profession label, singular or plural")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.year is None and args.profession is None:
            raise Invalid("Supply --year or --profession or both.")
        if args.year is not None and not re.fullmatch(r"20[0-9]{2}", args.year):
            raise Invalid("Use a four-digit year from the published table.")
        if args.profession is not None and not plain(args.profession):
            raise Invalid("Supply a nonblank profession.")
        page = fetch_text(URL)
        year = datetime.now(NZ).year
        skipped = []
        rows, latest = parse(page, year, skipped)
        profession = profession_key(args.profession)
        matches = [r for r in rows if r["year"] and (not args.year or args.year == r["year"])
                   and (not profession or profession_key(r["profession"]) == profession)]
        undated = [r["profession"] for r in rows if not r["year"]]
        meta = provenance(URL, OWNER, licence="Tribunal copyright", latest_data=latest)
        meta.update(total=len(rows) + len(skipped), matched=len(matches), undated_excluded=undated,
                    paging_complete=True, note=NOTE, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if skipped:
            meta["note"] += " Some rows could not be verified. The charge total may be incomplete."
        if int(latest) < year - 1:
            meta["note"] += " Stale table. The previous calendar year is missing."
        if not matches:
            if skipped:
                return error_envelope(6, "No verified match in partial table. Check skipped rows.", meta)
            return error_envelope(2, "No matching dated row. Charges and outcomes unknown.", meta)
        for row in matches:
            counts = row["counts"]
            if counts["Not Completed"] is not None and counts["Not Completed"] > counts["Charges Received"]:
                row["warning"] = "Not Completed exceeds Charges Received in the published table."
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error accessing annual statistics: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Annual table incomplete, changed or inconsistent.", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], *out["meta"].get("skipped", []), file=sys.stderr)
    else:
        meta = out["meta"]
        print(OWNER, "through", meta["latest_data"], meta["note"])
        print(meta["matched"], "matches in", meta["total"], "rows. Undated rows excluded:",
              ", ".join(meta["undated_excluded"]) or "none")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for r in out["results"]:
            print(r["year"], r["profession"], r.get("warning", ""))
            print(" | ".join(f"{k} {v if v is not None else 'unknown'}" for k, v in r["counts"].items()))
        print(URL, "retrieved", meta["retrieved_at"])
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
