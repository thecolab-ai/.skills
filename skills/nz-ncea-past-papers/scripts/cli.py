#!/usr/bin/env python3
"""Find public assessment resources on one NZQA NCEA standard page."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "New Zealand Qualifications Authority"
HOST = "www.nzqa.govt.nz"
BASE = "https://www.nzqa.govt.nz"
URL = BASE + "/ncea/assessment/view-detailed.do?standardNumber="
KINDS = ("exams", "schedules", "reports", "exemplars", "specifications", "pep")
WARNING = ("Only links listed by NZQA. Document years, not update dates. Page freshness and file availability "
           "unknown. Public files may be redacted. Does not confirm current standard status.")
class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def parse(page, standard):
    if "</html>" not in page or 'rel="next"' in page:
        raise ValueError("Incomplete or paged standard")
    heading, = re.findall(r"<h1>(.*?)</h1>", page, re.S)
    table, = re.findall(r'<table class="tableData noHover">(.*?)</table>', page, re.S)
    if clean(table) == "No files available.":
        raise Invalid("No files listed for that standard number")
    if clean(heading) not in (f"Standard {standard}", f"Standard {standard} (expired)"):
        raise ValueError("Unexpected standard number")
    title, = re.findall(r"<h3>(.*?)</h3>\s*<table class=\"noHover\">", page, re.S)
    if not clean(title) or "Viewing documents" not in page or "Download files as zip" not in table:
        raise ValueError("Missing title or end of resource list")
    rows = []
    sections = {"Achievement Standard": ("achievements", "specifications"),
                "External Assessment": ("specifications", "pep", "exams", "exemplars"),
                "Reports and Schedules": ("reports", "schedules")}
    allowed = ()
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(records) != table.count("<tr"):
        raise ValueError("Incomplete document rows")
    for record in records:
        label = clean(record)
        if not label or label == "Download files as zip":
            continue
        if label in sections:
            allowed = sections[label]
            continue
        name, links = re.findall(r"<td\b[^>]*>(.*?)</td>", record, re.S)
        name = clean(name)
        files = re.findall(r'<a href="([^"]+)" class="download [a-z]*">([^<]+)</a>', links)
        if not files or len(files) != links.count("<a "):
            raise ValueError("Missing file link")
        # Listening exams link the same ZIP twice with different CSS classes.
        for path, size in dict.fromkeys(files):
            parts = re.fullmatch(r"/nqfdocs/ncea-resource/([a-z]+)/(\d{4})/(?:level\d/)?([\w.-]+)", path)
            if not parts or parts[1] not in allowed:
                raise ValueError("Changed document path or grouping")
            kind, year, filename = parts.groups()
            if kind == "achievements":
                continue
            if (not re.search(r"\b" + year + r"\b", name) or not filename.startswith(standard + "-")
                    or not re.fullmatch(r"\([\d.,]+[KM]B\)", clean(size))):
                raise ValueError("Resource year, file or size mismatch")
            rows.append(dict(kind=kind, year=int(year), label=name, size_label=clean(size), url=BASE + path))
    if not rows:
        raise Invalid("No public assessment resources listed beyond the standard itself")
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate file links")
    return clean(title), rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("standard", help="Five-digit achievement standard number")
    parser.add_argument("--year", help="Year in NZQA's document label")
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--json", action="store_true")
    retry = None
    url = URL
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[1-9][0-9]{4}", args.standard):
            raise Invalid("Enter the five-digit standard number without a prefix")
        if args.year is not None and not re.fullmatch(r"20[0-9]{2}", args.year):
            raise Invalid("Enter a four-digit resource year")
        url += args.standard
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=16, max_bytes=800000)
        if final != url:
            raise ValueError("Unexpected standard redirect")
        title, rows = parse(raw.decode("iso-8859-1"), args.standard)
        matches = [r for r in rows if (not args.year or r["year"] == int(args.year))
                   and (not args.kind or r["kind"] == args.kind)]
        if not matches:
            raise Invalid("No matching resource listed for this standard, year and type")
        meta = provenance(url, OWNER, licence="NZQA copyright. Examination material restrictions apply.")
        meta.update(standard=args.standard, title=title, total=len(rows), returned=len(matches),
                    latest_data=None, paging_complete=True, warning=WARNING)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify NZQA resource list: {exc}"
    return error_envelope(code, message, provenance(url, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{standard} | {title} | {returned} of {total} | {warning}".format(**meta))
        for row in data["results"]:
            print(row["label"], row["size_label"], row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
