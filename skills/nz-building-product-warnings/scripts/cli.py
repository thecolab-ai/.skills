#!/usr/bin/env python3
"""Read the current warnings and bans section of MBIE's building product register."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Ministry of Business, Innovation and Employment"
SITE = "https://www.building.govt.nz"
PATH = "/building-code-compliance/warnings-and-bans-on-building-products"
INDEX = SITE + PATH
HEADING = "Current warnings and bans issued under the Building Act"
NOTE = ("Only notices in MBIE's current section. Page dates can be old. Subsequent changes unknown. "
        "These summaries do not establish safety, compliance or the full terms of a notice.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def date(text):
    value = datetime.strptime(text, "%d %B %Y").date()
    if value > nztime.now().date():
        raise ValueError("Unexpected future page or start date.")
    return value.isoformat()


def updated(page, title):
    if (page.count("</html>") != 1 or [clean(s) for s in re.findall(r"<h1>([^<]+)</h1>", page)] != [title]):
        raise ValueError("Wrong page or incomplete response.")
    stamp, = re.findall(r'<p class="posted">Last updated: ([^<]+)</p>', page)
    return date(stamp)


def entries(page):
    section, = re.findall(f"<h2>{HEADING}</h2>(.*?)<h2", page, re.S)
    listing = re.fullmatch(r"\s*<ul>(.*?)</ul>\s*", section, re.S)
    if not listing:
        raise ValueError("Unexpected current notice section.")
    result = []
    remaining = listing[1].strip()
    while remaining:
        match = re.match(r'<li><a href="(' + PATH + r'/[a-z0-9-]+)">([^<]+)</a>:([^<]+)</li>', remaining)
        if not match:
            raise ValueError("Unrecognised notice in MBIE list.")
        path, title, summary = map(clean, match.groups())
        kind = title.split()[-1].lower() if title else ""
        if kind not in {"warning", "ban"} or not summary.lower().startswith(kind + " "):
            raise ValueError("Unknown notice type or summary.")
        result.append(dict(title=title, kind=kind, url=SITE + path, summary=summary))
        remaining = remaining[match.end():].strip()
    if not 1 <= len(result) <= 10 or len({r["url"] for r in result}) != len(result):
        raise ValueError("Empty, excessive or duplicate notices.")
    return result


def detail(page, row):
    stamp = updated(page, row["title"])
    intro, = re.findall(r'<div class="richtext intro-text">\s*<p>([^<]+)</p>\s*</div>', page)
    scope = clean(intro)
    kind = row["kind"]
    if not scope.startswith(f"A {kind} has been "):
        raise ValueError("Unverified notice scope.")
    body, = re.findall(r"<!-- START WYSIWYG content -->(.*?)<!-- END WYSIWYG content -->", page, re.S)
    text = clean(re.sub("<[^>]+>", " ", body))
    pdf, reference, title = single_pdf(body)
    if clean(title) != row["title"]:
        raise ValueError("Mismatched PDF title.")
    parts = re.fullmatch(
        rf"(This {kind} is due to .+?\.) It relates to Building Code Clause ([A-Z][0-9] [^.]+)\. "
        rf"This {kind} is (?:declared|issued) from ([^.]+)\. " + re.escape(reference + ": " + row["title"])
        + r" \[PDF [^\]]+\]", text)
    if not parts:
        raise ValueError("Changed notice wording, clause, date or PDF.")
    reason, clause, start = parts.groups()
    row.update(scope=scope, reason=reason, building_code_clause=clause, effective_from=date(start),
               page_updated=stamp, reference=reference, pdf_url=SITE + pdf)


def single_pdf(body):
    notice, = re.findall(
        r'<a href="(/assets/Uploads/building-code-compliance/warnings-bans/[\w-]+\.pdf)">'
        r'<span class="icon-pdf"></span><span class="title-text">(\d{4}/\d+): ([^<]+)</span>', body)
    return notice


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={"www.building.govt.nz"}, timeout=12, max_bytes=1_000_000)


def run(argv):
    url = INDEX
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--json", action="store_true")
        parser.parse_args(argv)
        page = fetch(url)
        stamp = updated(page, "Warnings and bans on building products")
        meta = provenance(url, OWNER, latest_data=stamp, licence="Crown copyright, CC BY 4.0 unless indicated")
        rows = entries(page)
        for row in rows:
            url = row["url"]
            detail(fetch(url), row)
            row["retrieved_at"] = provenance(url, OWNER)["retrieved_at"]
        if len({r["reference"] for r in rows}) != len(rows):
            raise ValueError("Duplicate notice references.")
        meta.update(section=HEADING, total=len(rows), returned=len(rows), paging_complete=True,
                    date_basis="Index last updated", note=NOTE)
        return result_envelope(rows, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify complete MBIE notices: {exc}", provenance(url, OWNER))


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {INDEX} | updated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{HEADING} ({meta['total']})")
        print(NOTE)
        for row in out["results"]:
            print("{reference} | {title} | from {effective_from} | {building_code_clause}".format(**row))
            print(row["scope"], row["reason"])
            print("{url} | updated {page_updated} | retrieved {retrieved_at}".format(**row))
            print(row["pdf_url"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
