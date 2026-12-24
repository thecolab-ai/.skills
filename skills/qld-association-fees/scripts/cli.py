#!/usr/bin/env python3
"""Read Queensland Fair Trading's association, co-operative and partnership fees."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.qld.gov.au/community/fair-trading/associations-charities-and-non-for-profits/fair-trading-fees"
OWNER = "Queensland Office of Fair Trading"
LICENCE = "© The State of Queensland 2026. CC BY 4.0 unless otherwise stated."
SECTIONS = {"associations": "Incorporated associations fees", "cooperatives": "Co-operative fees",
            "partnerships": "Limited partnership fees"}
MONEY = r"\$[0-9]+\.[0-9]{2}"
AEST = timezone(timedelta(hours=10))
REFER = {"Approval of draft disclosure statement", "Approval, consent, exemption, order or certificate"}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def entry(heading, body):
    title = clean(heading)
    if (not title or "\ufffd" in title + clean(body)
            or re.search(r"<(?:s|strike|del)\b|line-through", heading + body, re.I)):
        raise ValueError("Missing or withdrawn text")
    if title in REFER:
        link, = re.findall(r'href="(https://www\.publications\.qld\.gov\.au/dataset/oft-registered-cooperative-forms/resource/[a-f0-9-]+)"', body)
        if clean(body) != "See the co-operatives fee schedule for details.":
            raise ValueError("Changed schedule reference")
        return dict(activity=title, fee_lines=None, schedule_url=link, note=clean(body))
    # Keep every list with the preceding paragraph. In particular the five
    # registry searches have different prices and units within one heading.
    lists = re.compile(r"(<p>.*?</p>)?\s*<ul>(.*?)</ul>", re.S)
    groups = lists.findall(body)
    extra = clean(lists.sub("", body))
    if extra and (title != "Search the limited partnership register" or extra != "Contact us to do a search."):
        raise ValueError("Unrecognised text outside fee lists")
    if not groups or len(groups) != body.count("<ul") or len(groups) != body.count("</ul>"):
        raise ValueError("Incomplete fee lists")
    lines = []
    for context, group in groups:
        items = re.findall(r"<li>(.*?)</li>", group, re.S)
        if clean(re.sub(r"<li>.*?</li>", "", group, flags=re.S)):
            raise ValueError("Unrecognised text outside fee items")
        if not items or len(items) != group.count("<li") or len(items) != group.count("</li>"):
            raise ValueError("Incomplete fee items")
        lines.extend(dict(condition=clean(context) or None, fee=clean(i)) for i in items)
    note = None
    patterns = [MONEY]
    if title in ("Lodge an annual report", "Notice of change of registered office"):
        note = "Exactly 28 days late is unspecified."
        patterns = [r"under 28 days late—" + MONEY, r"over 28 days late—" + MONEY]
    elif title in ("Certified copies of documents", "Uncertified copies of documents"):
        patterns = [MONEY + " for the first page", MONEY + " for each additional page"]
    elif title == "Prior approval of proposed rules for a co-operative":
        patterns = [MONEY + " per rule, up to a maximum of " + MONEY]
    elif title == "Copies of documents from an associations or charity file":
        patterns = [MONEY + " per page"]
    elif title == "Search the limited partnership register":
        if [r["condition"] for r in lines] != [
                "Search for a limited liability partnership (LLP):",
                "Search for an incorporated limited partnership (ILP):",
                "Get a photocopy of a document about a registered ILP:",
                "Get a certified copy of a document about a registered ILP:",
                "Apply for a certificate for an ILP:"]:
            raise ValueError("Missing or changed register search labels")
        patterns = ["no fee"] + [MONEY + " per page"] * 3 + [MONEY + " per certificate"]
    elif title in ("Change of details", "Dissolution or cessation of a partnership", "Notice of revocation"):
        if not lines[0]["condition"]:
            raise ValueError("Missing partnership conditions")
    if (len(patterns) != len(lines) or any(not re.fullmatch(pattern, line["fee"])
                                           for pattern, line in zip(patterns, lines))
            or clean(body).count("$") != sum(line["fee"].count("$") for line in lines)):
        raise ValueError("Changed amount, unit or condition")
    return dict(activity=title, fee_lines=lines, schedule_url=None, note=note)


def extract(page, today):
    if ("<h1>Fair trading fees</h1>" not in page or "</html>" not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Incomplete or paginated Fair Trading page")
    stamp, = re.findall(r"<dt>Last updated:</dt>\s*<dd>([^<]+)</dd>", page)
    updated = datetime.strptime(stamp.strip(), "%d %B %Y").date()
    basis, = re.findall(r"On 1 July \d{4}, our fees and charges increased by [\d.]+% in line with the government’s indexation policy\.", clean(page))
    effective = datetime.strptime(basis.split(",")[0][3:], "%d %B %Y").date()
    if not effective <= updated <= today or effective.year != today.year - int(today.month < 7):
        raise ValueError("Stale, future or inconsistent fee dates")
    parts = page.split('<div class="accordion-body">')
    if len(parts) != len(SECTIONS) + 1:
        raise ValueError("Changed fee sections")
    rows, skipped = [], []
    for i, section in enumerate(SECTIONS.values()):
        label = parts[i].rsplit("<button", 1)[-1].partition(">")[2].partition("</button>")[0]
        if clean(label) != section:
            raise ValueError("Changed fee section order or title")
        block = parts[i+1].split("</div>", 1)[0].strip()
        pieces = re.split(r"(?=<h3\b)", block)
        if pieces[0] or not pieces[-1].startswith("<h3>More information</h3>") or len(pieces) < 3:
            raise ValueError(f"Incomplete fee headings in {section}")
        entries = [part.partition("</h3>") for part in pieces[1:-1]]
        counts = Counter(clean(h).casefold() for h, _, _ in entries)
        for pos, (heading, sep, body) in enumerate(entries, 1):
            title = clean(heading)
            try:
                if not sep or not heading.startswith("<h3>") or counts[title.casefold()] != 1:
                    raise ValueError("Changed or repeated activity")
                row = entry(heading, body)
                rows.append(dict(section=section, **row))
            except ValueError as exc:
                skipped.append(dict(section=section, position=pos, activity=title, reason=str(exc)))
    return updated.isoformat(), effective.isoformat(), basis, rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", choices=SECTIONS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.qld.gov.au"}, timeout=16, max_bytes=700_000)
        updated, start, basis, rows, skipped = extract(page, today or datetime.now(AEST).date())
        matches = [r for r in rows if r["section"] == SECTIONS[args.group]]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated)
        meta.update(currency="AUD", effective_from=start, indexation=basis, total=len(rows)+len(skipped),
                    returned=len(matches), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        if not matches:
            return error_envelope(6, "No readable activities in this section", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Queensland fees: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(LICENCE, "AUD.", m["indexation"])
        print(data["results"][0]["section"], m["returned"], "of", m["total"], "activities")
        if m["partial"]:
            print("Partial. Skipped", m["skipped"])
        for row in data["results"]:
            print(row["activity"])
            if row["note"]:
                print(" ", row["note"], row["schedule_url"] or "")
            for item in row["fee_lines"] or []:
                print(" ", item["condition"] or "", item["fee"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
