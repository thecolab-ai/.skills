#!/usr/bin/env python3
"""Read Services Australia's fortnightly Youth Allowance rates."""
import argparse
from datetime import datetime
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

NEXT_PAGE = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=\s|["'])|next(?=\s|>))""", re.I)

HOST = "www.servicesaustralia.gov.au"
URL = "https://www.servicesaustralia.gov.au/how-much-youth-allowance-for-students-and-apprentices-you-can-get?context=43916"
JOB = "https://www.servicesaustralia.gov.au/how-much-youth-allowance-for-job-seekers-you-can-get?context=43921"
OWNER = "Services Australia"
CREDIT = "© Commonwealth of Australia, Services Australia. CC BY 4.0 for covered material"
LABELS = {
    "higher": [
        "Single and live at your parent’s home",
        "Single and need to live away from home",
        "A couple, with no children",
    ],
    "student": [
        "Single, no children, younger than 18, and live at your parent’s home",
        "Single, no children, younger than 18, living away from your parent’s home",
        "Single, no children, 18 or older and live at your parent’s home",
        "Single, no children, 18 or older, living away from your parent’s home",
        "Single, with children",
        "A couple, with no children",
        "A couple, with children",
    ],
    "jobseeker": [
        "Single, no children, younger than 18, and live at your parent’s home",
        "Single, no children, younger than 18, living away from your parent’s home to study, train or look "
        "for work",
        "Single, no children, 18 or older and live at parent’s home",
        "Single, no children, 18 or older and need to live away from parent’s home",
        "Single, with children",
        "A couple, with no children",
        "A couple, with children",
        "Single, job seeker, principal carer and exempt from mutual obligation requirements because you: | are "
        "a registered and active foster carer | home school your children | teach your children by distance "
        "education | care for a related child you’re not the parent of, as directed by a Parenting Order "
        "through Family Court. | You’re a single, job seeker, exempt from mutual obligation requirements "
        "because you’re the main carer of a large family. This means 4 or more dependent children younger "
        "than 16 or 16 to 19 in secondary school.",
    ],
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Compare typography without rewriting age thresholds or counts."""
    text = unicodedata.normalize("NFD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("’", "'").replace("‘", "'")
    text = re.sub(r"(?<=[^\W\d_])[-‐‑‒–—―](?=[^\W\d_])", " ", text)
    return " ".join(text.split())


def text(element):
    return " ".join("".join(element.itertext()).split())


def hidden(attrs):
    return ("hidden" in attrs or (attrs.get("aria-hidden") or "").lower() == "true"
            or re.search(r"line-through|display\s*:\s*none|visibility\s*:\s*hidden", attrs.get("style") or "", re.I))


def unsafe_markup(element, allowed):
    return any(t.tag not in allowed or hidden(t.attrib) for t in element.iter())


class TableVisibility(HTMLParser):
    """Check wrappers outside the table. Individual rows are validated separately."""

    def __init__(self):
        super().__init__()
        self.containers = []
        self.visible = []

    def handle_starttag(self, tag, attrs):
        if tag in ("article", "aside", "body", "div", "main", "section", "template"):
            self.containers.append((tag, tag == "template" or hidden(dict(attrs))))
        if tag == "table":
            self.visible.append(not any(flag for _, flag in self.containers))

    def handle_endtag(self, tag):
        if self.containers and self.containers[-1][0] == tag:
            self.containers.pop()


def rates(page, group):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    tables = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    if not tables or any("fortnightly payment from" in t for t in tables[1:]):
        raise ValueError("Missing or ambiguous dated rate table")
    visibility = TableVisibility()
    visibility.feed(page)
    visibility.close()
    index = 1 if group == "higher" else 0
    if len(visibility.visible) != len(tables) or index >= len(tables) or not visibility.visible[index]:
        raise ValueError("Hidden or ambiguous rate table")
    table = tables[index]
    if group == "higher":
        sections = re.findall(r'<h2><a id="otherrates"[^>]*></a>Other rates</h2>(.*?)(?=<h2\b)', page, re.S)
        if len(tables) != 2 or len(sections) != 1:
            raise ValueError("Missing or changed Other rates section")
        section = sections[0]
        intro, found, conditions = section.partition(table)
        headings = re.findall(r"<h3>([^<]+)</h3>", conditions)
        if (not found or "higher rate of Youth Allowance" not in intro
                or [plain(h) for h in headings] != [plain("When you’ve been on long term income support"),
                                                     plain("When you’re studying an English language course")]):
            raise ValueError("Changed Other rates content")
    match = re.fullmatch(r"(<table\b[^>]*>)\s*(<thead>.*?</thead>)\s*(<tbody>)(.*?)</tbody>\s*</table>",
                         table, re.S)
    if not match:
        raise ValueError("Unrecognised table structure")
    opening, header, _, body = match.groups()
    head = ET.fromstring(opening + header + "</table>")
    first, second = head.findall("./thead/tr/th")
    title = "Your circumstances" if group == "jobseeker" else "Your situation"
    date_suffix = "" if group == "higher" else r" from (\d{1,2} [A-Za-z]+ \d{4})"
    heading = re.fullmatch("Your maximum fortnightly payment" + date_suffix, text(second))
    if (text(first) != title or not heading
            or unsafe_markup(head, ("table", "thead", "tr", "th", "strong", "span"))):
        raise ValueError("Changed or undated table heading")
    effective = None if group == "higher" else datetime.strptime(heading[1], "%d %B %Y").date()
    pattern = r"<tr\b[^>]*>.*?</tr>"
    if re.sub(pattern, "", body, flags=re.S).strip():
        raise ValueError("Unrecognised table structure")
    entries = []
    for raw in re.findall(pattern, body, re.S):
        try:
            row = ET.fromstring(raw)
            condition, amount = row
            label = " ".join(" ".join(condition.itertext()).split())
            valid = (condition.tag == amount.tag == "td" and "\ufffd" not in raw
                     and not unsafe_markup(row, ("tr", "td", "p", "ul", "li", "strong", "span", "b", "a"))
                     and not re.search(r"\b(?:row|col)span=", raw, re.I))
            if condition.find("ul") is not None:
                formatted = " | ".join(text(e) for e in condition.iter() if e.tag in ("p", "li"))
                valid = valid and formatted.replace(" | ", " ") == label
                label = formatted
            entries.append((label, text(amount), valid))
        except (ValueError, ET.ParseError):
            entries.append(("", "", False))
    expected = {plain(label): label for label in LABELS[group]}
    labels = [plain(label) for label, _, _ in entries]
    rows, skipped = [], []
    for i, (label, amount, valid) in enumerate(entries, 1):
        key = plain(label)
        if (not valid or key not in expected or labels.count(key) != 1
                or not re.fullmatch(r"\$(?:[1-9]\d{2}|[1-9],\d{3})\.\d{2}", amount, re.ASCII)):
            skipped.append(f"Row {i} (changed condition, duplicate or invalid rate)")
            continue
        rows.append(dict(condition=label, maximum_aud=amount))
    if not rows:
        raise ValueError("No verifiable fortnightly rates")
    present = {plain(r["condition"]) for r in rows}
    missing = [label for key, label in expected.items() if key not in present]
    return rows, skipped, missing, effective


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"),
            sorted(parse_qsl(parts.query, keep_blank_values=True)))


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000, expect_json=False)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested source or filters")
    return body.decode("utf-8", "replace")


def lookup(args, url):
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    page = fetch(url)
    if "</html>" not in page or NEXT_PAGE.search(page) or "load more" in page.lower():
        raise ValueError("Incomplete Youth Allowance page")
    stamp, = re.findall(r"Page last updated: (\d{1,2} \w+ \d{4})\.", page)
    modified, = re.findall(r'"dateModified": "([^"]+)"', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    dates = [(1, 1)] if args.group == "student" else [(1, 1), (3, 20), (9, 20)]
    expected = max(today.replace(month=m, day=d) for m, d in dates if (m, d) <= (today.month, today.day))
    if (updated != datetime.strptime(modified, "%Y-%m-%dT%H:%M:%S%z").date()
            or updated > today):
        raise ValueError("Conflicting or future page dates")
    rows, skipped, missing, effective = rates(page.replace("&nbsp;", " "), args.group)
    meta = provenance(url, OWNER, licence=CREDIT, latest_data=effective.isoformat() if effective else None)
    notice = "Guide only. Income, assets and parental means tests can affect payments."
    if effective is None:
        notice += (" Other rates for students and Australian Apprentices. No effective date given. "
                   "Additional conditions apply for long term income support or English language study. "
                   "See " + url + "#otherrates")
    elif effective > today:
        notice += " Future schedule, not yet in effect. Current rates unknown."
    elif effective < expected:
        notice += " Possibly stale. This table predates the expected update on " + expected.isoformat() + "."
    if args.group == "student":
        notice += " Students and Australian Apprentices. Excludes the separate higher rates under Other rates."
    meta.update(group=args.group, page_updated=updated.isoformat(), returned=len(rows), total_expected=len(LABELS[args.group]),
                partial=bool(skipped or missing), skipped=skipped, skipped_count=len(skipped), missing=missing,
                currency="AUD", period="fortnight", paging_complete=True, notice=notice)
    return result_envelope(rows, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--group", choices=tuple(LABELS), default="student")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        url = JOB if args.group == "jobseeker" else URL
        data = lookup(args, url)
    except (ValueError, ET.ParseError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify Youth Allowance rates: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))

    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, m["source_url"])
        date = "from " + m["latest_data"] if "latest_data" in m else "undated"
        print("Youth Allowance {group} | {date} | page updated {page_updated} | retrieved {retrieved_at} | {returned} of {total_expected}".format(date=date, **m))
        print("Maximum AUD per fortnight", "|", m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped"], "Unknown", m["missing"])
        for row in data["results"]:
            print("{maximum_aud} | {condition}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
