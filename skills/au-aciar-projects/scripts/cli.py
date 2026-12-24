#!/usr/bin/env python3
"""Read one ACIAR public research project by code."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.aciar.gov.au"
ROOT = "https://" + HOST + "/project"
OWNER = "Australian Centre for International Agricultural Research"
RIGHTS = "© Australian Centre for International Agricultural Research. No open licence verified."
ZONE = "Australia/Sydney"
NOTE = ("Published project budget in AUD. No breakdown of payments, spending or contributions inferred. "
        "Duration is as listed by month. Project status unknown. Canberra dates (AEST/AEDT).")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def one(text, pattern, field):
    values = re.findall(pattern, text, re.S)
    if len(values) != 1 or not clean(values[0]):
        raise ValueError(f"Missing or ambiguous {field}")
    return clean(values[0])


def month(page, label):
    tag = r"<dt>" + label + r'</dt>\s*<dd>\s*<time datetime="([^"]+)">([^<]+)</time>\s*</dd>'
    (stamp, name), = re.findall(tag, page, re.S)
    value = datetime.fromisoformat(stamp)
    if value.strftime("%b %Y") != clean(name):
        raise ValueError("Conflicting duration labels")
    return value.strftime("%Y-%m")


def parse(page, url, code, today):
    if "</html>" not in page or re.search(r'class="pagination', page):
        raise ValueError("Incomplete or paginated project")
    empty_page.no_next_page(page)
    if one(page, r'<link rel="canonical" href="([^"]+)"', "project URL").lower() != url:
        raise ValueError("Unexpected project URL")
    heading, = re.findall(r"<h1>(.*?)</h1>", page, re.S)
    title = clean(heading)
    if not title:
        raise ValueError("Missing project title")
    (stamp, label), = re.findall(r'Last updated:</h3>.*?<time value="([^"]+)">([^<]+)</time>', page, re.S)
    updated = datetime.strptime(clean(label), "%d %B %Y").date()
    if updated != datetime.fromisoformat(stamp).date() or updated > today:
        raise ValueError("Unverified page date")
    details, = re.findall(r'(<h3 class="field__label">Location</h3>.*?)</aside>', page, re.S)
    if re.search(r"<(?:s|strike|del)\b|line-through|\shidden(?=[\s=>])|display\s*:\s*none|\ufffd", html.unescape(details + heading), re.I):
        raise ValueError("Withdrawn or unreadable project information")
    published = one(details, r">Project code</h3>(.*?)</div>", "project code")
    if published.upper() != code:
        raise ValueError("Project code mismatch")
    program = one(details, r">Program</h3>(.*?)</div>", "program")
    block, = re.findall(r">Location</h3>\s*<ul[^>]*>(.*?)</ul>", details, re.S)
    places = [clean(x) for x in re.findall(r"<li\b[^>]*>(.*?)</li>", block, re.S)]
    if not places or not all(places) or " ".join(places) != clean(block):
        raise ValueError("Unverified location list")
    start, end = month(details, "Start"), month(details, "End")
    if start > end:
        raise ValueError("Reversed project dates")
    budget = one(details, r">Budget</h3>(.*?)</div>", "budget")
    if not re.fullmatch(r"AUD [1-9]\d{0,2}(?:,\d{3})*", budget):
        raise ValueError("Unverified AUD budget")
    warnings = []
    organisation = None
    if ">Commissioned organisation</h3>" in details:
        organisation = one(details, r">Commissioned organisation</h3>\s*"
                            r'<div class="field__item">((?:(?!</?div\b).)*)</div>\s*</div>',
                            "commissioned organisation")
    else:
        warnings.append("Commissioned organisation unknown")
    if end < today.strftime("%Y-%m"):
        warnings.append("Listed end month has passed")
    if (today - updated).days > 365:
        warnings.append("Page last updated over a year ago")
    row = dict(code=published, title=title, program=program, locations=places, start_month=start,
               end_month=end, budget_aud=int(budget[4:].replace(",", "")),
               commissioned_organisation=organisation, warnings=warnings)
    return row, updated.isoformat()


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("code", help="project code such as CROP/2025/106")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[a-zA-Z]{2,8}([/-])[0-9]{4}\1[0-9]{3}", args.code):
            raise Invalid("Expected an ACIAR code like CROP/2025/106")
        code = args.code.upper().replace("-", "/")
        url += "/" + code.lower().replace("/", "-")
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=650_000, same_page=True)
        row, updated = parse(page, url, code, today or datetime.now(ZoneInfo(ZONE)).date())
        meta = provenance(url, OWNER, licence=RIGHTS, latest_data=updated)
        meta.update(total=1, returned=1, paging_complete=True, timezone=ZONE, currency="AUD", note=NOTE)
        return result_envelope([row], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited:
            return error_envelope(2, "No page at the standard project URL. Other paths unknown.", provenance(url, OWNER))
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message = str(exc)
        if code == 4:
            message += " The site may refuse cloud servers. Try a home connection."
        return error_envelope(code, message, provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify ACIAR project: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(RIGHTS, m["source_url"], "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(NOTE)
        row, = data["results"]
        print(row["code"], row["title"], row["program"], sep=" | ")
        print("Locations", ", ".join(row["locations"]), "| duration", row["start_month"], "to", row["end_month"])
        print("Budget AUD", format(row["budget_aud"], ","), "| commissioned organisation",
              row["commissioned_organisation"] or "unknown")
        for warning in row["warnings"]:
            print("Warning", warning)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
