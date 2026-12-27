#!/usr/bin/env python3
"""Read the Building Practitioners Board's public complaint decision index."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Ministry of Business, Innovation and Employment"
BASE = "https://www.lbp.govt.nz/complaints-and-past-decisions/past-complaint-decisions/search/"
NOTE = ("Published index labels only. Dates are NZ calendar dates. Stages may repeat grounds and penalties. "
        "Check the decision and any suppression orders before relying on or sharing details. "
        "Current licence status, later proceedings and index update date unknown.")
REQUIRED_FIELDS = {"Complaint number", "Licence class", "Decision date", "Disciplinary grounds"}
FIELDS = REQUIRED_FIELDS | {"Penalty"}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def decision(card, number):
    title, = re.findall(r'<h3 class="process-title">([^<]+)</h3>', card)
    citation = re.search(
        r"((?:\[\d{4}(?:\s+BPB)?\]\s*(?:BPB\s+)?(?:CB)?|(?<!\w)BPB\s+(?:CB)?|(?<!\w)CB)"
        + re.escape(number[2:]) + r")(?![0-9])"
        r"(?:(?:\s*[–—-]\s*|\s+)([A-Za-z0-9][A-Za-z0-9 &/().,'’:;–—-]*))?$",
        clean(title),
        re.I,
    )
    if not citation or (citation[2] and re.search(r"\bCB\s*\d+", citation[2], re.I)):
        raise ValueError("Unexpected citation or stage.")
    details, = re.findall(r'<ul class="process-details">(.*?)</ul>', card, re.S)
    values = {}
    blocks = re.findall(r"<li\b[^>]*>(.*?)</li>", details, re.S)
    if details.count("<li") != len(blocks):
        raise ValueError("Incomplete fields.")
    for block in blocks:
        key, = re.findall(r'<span class="process-term">([^<:]+):\s*</span>', block)
        if key in {"LBP number", "Region", "Summary"}:
            continue
        if key not in FIELDS or key in values:
            raise ValueError("Unexpected or duplicate field.")
        content = block.split("</span>", 1)[1]
        pattern = r'<span class="process-value">([^<>]+)</span>'
        labels = [clean(x) for x in re.findall(pattern, content)]
        if not labels or not all(labels) or re.sub(pattern, "", content).strip():
            raise ValueError("Missing or incomplete label.")
        values[key] = labels
    if not REQUIRED_FIELDS.issubset(values) or values["Complaint number"] != [number]:
        raise ValueError("Incomplete record or different complaint number.")
    raw, = values["Decision date"]
    date = datetime.strptime(raw, "%B %d, %Y").date()
    if date > nztime.now().date():
        raise ValueError("Unexpected future decision date.")
    stage = citation[2].strip() if citation[2] else None
    return dict(complaint=number, citation=citation[1], stage=stage, decision_date=date.isoformat(),
                licence_classes=[v.rstrip(",") for v in values["Licence class"]],
                grounds=values["Disciplinary grounds"], penalties=values.get("Penalty", []))


NO_MATCH = "There are no results that match your search"


def parse(source, number):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", source, flags=re.I | re.S)
    if (page.count("</html>") != 1 or "<h1>Past complaint decisions</h1>" not in page
            or re.findall(r'<input type="search" name="q" value="([^"]*)"', page) != [number]):
        raise ValueError("Incomplete response or search was not applied.")
    counts = re.findall(r'Displaying <span class="js-listing-numshowing">(\d+)</span> of (\d+) results', page)
    cards = re.findall(r'<article class="listing-item processlist-item"[^>]*>(.*?)</article>', page, re.S)
    empty = re.findall(r"<p\b[^>]*>\s*There are no results that match your search\.?\s*</p>", page)
    if empty:
        if (len(empty) != 1 or counts not in ([], [("0", "0")])
                or (not counts and "js-listing-numshowing" in page)
                or re.search(r"processlist-item|process-title", page)):
            raise ValueError("Conflicting complaint search results.")
        empty_page.check(source, region="main", notice=NO_MATCH, fields={"q": number},
                         aside=("Summaries of past complaint decisions by the Board.",))
        return []
    if not counts or not cards:
        raise ValueError("No verifiable matches for this complaint number.")
    (shown, total), = counts
    if (len(cards) != int(total) or shown != total
            or page.count('class="process-title"') != len(cards)):
        raise ValueError("Empty, paged or incomplete search. Check the index directly.")
    empty_page.whole_list(source)
    rows = [decision(card, number) for card in cards]
    if len({(r["citation"], r["decision_date"], r["stage"]) for r in rows}) != len(rows):
        raise ValueError("Cannot distinguish repeated entries.")
    return rows


def run(argv):
    url = BASE
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("complaint")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        number = args.complaint.strip().upper()
        if not re.fullmatch("CB[0-9]{4,6}", number):
            raise Invalid("Supply one complaint number, CB followed by four to six digits.")
        url += "?q=" + number
        page = nzfetch.fetch_text(url, allowed_hosts={"www.lbp.govt.nz"}, timeout=15, max_bytes=1_000_000, same_page=True)
        rows = parse(page, number)
        meta = provenance(url, OWNER, licence="© Crown copyright. Acknowledge source and copyright.")
        meta.update(total=len(rows), returned=len(rows), paging_complete=True, note=NOTE,
                    latest_data=max((r["decision_date"] for r in rows), default=None),
                    date_basis="Latest decision date in this result")
        if not rows:
            meta["note"] += " No decisions listed for this number. Complaint status unknown."
        return result_envelope(rows, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        blocked = isinstance(exc, nzfetch.Blocked)
        message = f"Site blocked this connection: {exc}" if blocked else f"Network error: {exc}"
        return error_envelope(4 if blocked else 5, message, provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ValueError:
        return error_envelope(6, "No complete, unambiguous set of decisions for this complaint. "
                              "Check the number and public index.", provenance(url, OWNER))


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | © Crown copyright | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(meta["total"], "index entries.", meta["note"])
        for row in out["results"]:
            print(row["complaint"], row["citation"], row["decision_date"], row["stage"] or "Stage unspecified")
            for key in ("licence_classes", "grounds", "penalties"):
                print(key, " | ".join(row[key]) or "none listed")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
