#!/usr/bin/env python3
"""Read one Queensland Government SmartJobs ad by its public reference."""
import argparse
import json
import re
import sys
from datetime import datetime
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://smartjobs.qld.gov.au/"
OWNER = "Queensland Government"
LICENCE = "CC BY 4.0 unless otherwise noted, State of Queensland"
ZONE = "Australia/Brisbane"
HEADINGS = ["Position status", "Position type", "Occupational group", "Classification",
            "Workplace Location", "Job ad reference", "Closing date"]
NOTICE = ("Single advertisement. Closing time and current availability unknown. "
          "Position status describes the employment arrangement.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def parse(page, reference, today):
    if "Continue to the job search" in page and 'id="details"' not in page:
        raise InvalidInput("SmartJobs returned the search page. Ad unavailable or unknown.")
    if "</html>" not in page or "\ufffd" in page or 'rel="next"' in page:
        raise ValueError("incomplete or paginated advertisement")
    payload, = re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S)
    posting = json.loads(payload)
    if posting["@type"] != "JobPosting" or posting["identifier"]["value"] != reference:
        raise ValueError("wrong reference or posting type")
    agency = unescape(posting["hiringOrganization"]["name"]).strip()
    title = unescape(posting["title"]).strip()
    headings = [clean(t) for t in re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)]
    if not agency or not title or headings.count(title) != 1:
        raise ValueError("missing agency or conflicting job title")
    if page.count('id="details"') != 1:
        raise ValueError("missing or duplicate job details")
    table, = re.findall(r'<div id="details">\s*<p><h2>Job details</h2></p>\s*<table>(.*?)</table>', page, re.S)
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) < len(HEADINGS) or table.count("<tr") != len(rows):
        raise ValueError("incomplete job details")
    details = {}
    for name, row in zip(HEADINGS, rows):
        label, = re.findall(r"<th>(.*?)</th>", row, re.S)
        cell, = re.findall(r"<td>(.*?)</td>", row, re.S)
        if clean(label) != name or not clean(cell) or table.count(f"<th>{name}</th>") != 1:
            raise ValueError(f"missing or changed {name}")
        details[name] = clean(cell)
    posted = datetime.strptime(posting["datePosted"], "%Y-%m-%d").date()
    closes = datetime.strptime(details["Closing date"], "%d-%b-%Y").date()
    if details["Job ad reference"] != reference or closes.isoformat() != posting["validThrough"]:
        raise ValueError("ad reference or closing date disagrees with structured listing")
    if posted > today or closes < posted:
        raise ValueError("future posting or reversed dates")
    if closes < today:
        raise InvalidInput(f"Published closing date {closes} has passed. Availability unknown.")
    return dict(reference=reference, title=title, agency=agency, position_status=details["Position status"],
                position_type=details["Position type"], classification=details["Classification"],
                occupational_group=details["Occupational group"], workplace_location=details["Workplace Location"],
                posted=posted.isoformat(), closes=closes.isoformat())


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("reference", help="SmartJobs job ad reference including QLD prefix")
    parser.add_argument("--json", action="store_true")
    meta = provenance(ROOT, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        reference = args.reference.strip().upper()
        if not re.fullmatch(r"QLD/[A-Z0-9]{3,24}(?:/[A-Z0-9]{1,12})?", reference):
            raise InvalidInput("supply a QLD/number/year job ad reference")
        url = ROOT + "jobs/" + reference.replace("/", "-")
        meta = provenance(url, OWNER, licence=LICENCE)
        page = nzfetch.fetch_text(url, allowed_hosts={"smartjobs.qld.gov.au"}, timeout=15, max_bytes=800_000)
        row = parse(page, reference, datetime.now(ZoneInfo(ZONE)).date())
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=row["posted"])
        meta.update(total=1, returned=1, paging_complete=True, time_zone=ZONE, warning=NOTICE)
        return result_envelope([row], meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Brisbane timezone unavailable", meta)
    except nzfetch.FetchError as exc:
        if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")):
            return error_envelope(2, "Advertisement unavailable. Reference or current listing unknown.", meta)
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, "SmartJobs request failed", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify job advertisement: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
