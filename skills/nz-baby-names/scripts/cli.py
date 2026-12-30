#!/usr/bin/env python3
"""Published NZ first-name counts by registration year and sex."""
import html
import argparse
from collections import Counter
import csv
from datetime import date, datetime
import io
import json
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "catalogue.data.govt.nz"
URL = f"https://{HOST}/dataset/baby-name-popularity-over-time"
OWNER = "Department of Internal Affairs"
NOTE = ("NZ registration year, which may differ from birth year. Only published first names "
        "with at least 10 registrations, M and F only. Missing does not mean zero. "
        "Automatic first-name splitting and damaged characters can affect spellings.")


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


def fetch_file(url, limit, timeout):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, max_bytes=limit, timeout=timeout)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page")
    return body


def release(html, today):
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    if len(scripts) != 1 or not html.rstrip().endswith("</html>"):
        raise ValueError("Incomplete catalogue page")
    graph = json.loads(scripts[0])["@graph"]
    dataset, = [x for x in graph if x["@type"] == "schema:Dataset"]
    owner, = [x for x in graph if x["@id"] == dataset["schema:publisher"]["@id"]]
    links = [r["@id"] for r in dataset["schema:distribution"]]
    item, = [x for x in graph if x["@id"] in links and x.get("schema:encodingFormat") == "CSV"]
    if (owner["schema:name"] != OWNER or dataset["schema:name"] != "Baby Name popularity over time"
            or not re.fullmatch(r"https://creativecommons\.org/licenses/by/4\.0/", dataset["schema:license"])):
        raise ValueError("Unexpected dataset or licence")
    link = item["schema:url"]
    match = re.fullmatch(r"https://catalogue\.data\.govt\.nz/dataset/[a-f0-9-]{36}/resource/"
                         r"[a-f0-9-]{36}/download/baby-names-1900-to-(\d{4})\.csv", link)
    if (not match or not link.startswith(item["@id"] + "/download/")
            or "10 or more instances" not in item["schema:description"]
            or "1900-" + match[1] not in item["schema:description"]):
        raise ValueError("Cannot verify annual release or coverage")
    end = date(int(match[1]), 12, 31)
    if end >= today:
        raise ValueError(f"Stale or future annual release through {end.year}")
    return link, item["schema:contentSize"], end


def records(raw, latest):
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig", errors="replace"), newline=""), strict=True)
    if next(reader, None) != ["Year", "Sex", "Name", "Count"]:
        raise ValueError("Changed first-name columns")
    rows = []
    skipped = []
    for line, row in enumerate(reader, 2):
        fields = (row + [""] * 4)[:4]
        stamp, sex, name, count = fields
        year = int(stamp) if re.fullmatch("[0-9]{4}", stamp) else None
        if (len(row) != 4 or year is None or not 1900 <= year <= latest or sex not in ("M", "F")
                or not re.fullmatch("[1-9][0-9]{1,6}", count)
                or not name.strip() or name.strip() != name or not name.isprintable()
                or "?" in name or "\ufffd" in name):
            skipped.append(dict(record=line, year=year, sex=sex if sex in ("M", "F") else None,
                                reason="Unreadable spelling, invalid fields or unpublished count"))
            continue
        rows.append((year, sex, name, int(count), line))
    counts = Counter(row[:3] for row in rows)
    valid = []
    for year, sex, name, count, line in rows:
        if counts[year, sex, name] != 1:
            skipped.append(dict(record=line, year=year, sex=sex, reason="Duplicate name in group"))
        else:
            valid.append(dict(year=year, sex=sex, name=name, registrations=count))
    groups = {(r["year"], r["sex"]) for r in valid}
    if not valid or any((year, sex) not in groups for year in range(1900, latest + 1) for sex in ("M", "F")):
        raise ValueError("Missing or unreadable registration year or sex group")
    return valid, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Exact first name, case insensitive, defaults to all years")
    parser.add_argument("--year", type=int, help="Registration year, default latest without --name")
    parser.add_argument("--sex", choices=("F", "M"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0, Department of Internal Affairs, reformatted")
    try:
        args = parser.parse_args(argv)
        if args.name is not None and not plain(args.name):
            raise Invalid("Give a non-empty first name")
        today = datetime.now(NZ).date()
        html = fetch_file(URL, 500_000, 15).decode("utf-8", "replace")
        link, size, end = release(html, today)
        year = args.year
        if year is None and not args.name:
            year = end.year
        if year is not None and not 1900 <= year <= end.year:
            raise Invalid(f"Choose a registration year from 1900 through {end.year}")
        time.sleep(10)  # catalogue robots.txt crawl delay
        raw = fetch_file(link, 5_000_000, 20)
        if len(raw) != size:
            raise ValueError("CSV length differs from catalogue")
        rows, skipped = records(raw, end.year)
        name = plain(args.name) if args.name else None
        matches = [r for r in rows if (year is None or r["year"] == year)
                   and (not args.sex or args.sex == r["sex"]) and (not name or name == plain(r["name"]))]
        matches.sort(key=lambda r: (-r["year"], -r["registrations"], r["name"], r["sex"]))
        meta.update(source_url=link, catalogue=URL, latest_data=end.isoformat(), note=NOTE,
                    registration_year=year, total=len(rows) + len(skipped), returned=len(matches),
                    skipped_count=len(skipped), skipped=skipped, paging_complete=True,
                    partial=bool(skipped or (today - end).days > 366))
        if (today - end).days > 366:
            meta["warning"] = "Release over a year old. A newer annual file may be pending."
        if not matches and skipped:
            return error_envelope(6, "No verified match in incomplete records", meta)
        elif not matches:
            raise Invalid("No matching published, readable name in this selection. " + NOTE)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        return error_envelope(6, f"Cannot verify first-name data: {exc}", meta)


def main(argv):
    result = lookup(argv)
    print(json.dumps(result, ensure_ascii=False))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
