#!/usr/bin/env python3
"""Read Services Australia's calendar-year Medicare or PBS Safety Net thresholds."""
import argparse
from datetime import datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.servicesaustralia.gov.au"
URL = f"https://{HOST}/what-are-medicare-safety-nets-thresholds?context=22001"
PBS = f"https://{HOST}/pbs-safety-net-thresholds?context=22016"
OWNER = "Services Australia"
CREDIT = "© Commonwealth of Australia, Services Australia. CC BY 4.0 for covered material"
VERIFIED = "Only verified payments count towards the threshold."
CARD = "Once you reach the threshold, you’ll need to apply for a PBS Safety Net card to get cheaper medicines."
BRAND = "If you choose a more expensive brand it may cost you more."
COLUMNS = ["Thresholds", "Threshold amount", "Who it’s for", "What counts towards the threshold",
           "What benefit you’ll get back"]
ORIGINAL = "Original Medicare Safety Net (OMSN)"
GENERAL = "Extended Medicare Safety Net (EMSN)- General"
CONCESSION = "Extended Medicare Safety Net (EMSN) - Concessional and Family Tax Benefit Part A"
OUT_OF_POCKET = "Your out of pocket amount for the calendar year."
GROUPS = {
    ORIGINAL: ("Everyone in Medicare", "Your gap amount for the calendar year.",
               "100% of the schedule fee for out of hospital services."),
    GENERAL: ("Everyone in Medicare", OUT_OF_POCKET,
              "80% of out of pocket costs or the EMSN benefit caps for out of hospital services."),
    CONCESSION: ("Concession cardholders and families eligible for Family Tax Benefit Part A", OUT_OF_POCKET,
                 "80% of out of pocket costs or the EMSN benefits caps for out of hospital services."),
}
PATIENTS = ["concession card holders", "general patients"]
THRESHOLD = r"\$(?:[1-9]\d{2,3}|[1-9],\d{3})\.\d{2}"
CHARGE = r"\$[1-9]\d?\.\d{2}"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(element):
    return " ".join("".join(element.itertext()).split())


def withdrawn(tag, attrs):
    return (tag in {"s", "del", "strike", "template", "script", "style"} or "hidden" in attrs
            or (attrs.get("aria-hidden") or "").strip().lower() == "true"
            or re.search(r"line-through|display\s*:\s*none|visibility\s*:\s*(hidden|collapse)",
                         attrs.get("style") or "", re.I))


class Ancestors(HTMLParser):
    """Check wrappers outside the extracted XML fragment."""
    def __init__(self):
        super().__init__()
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag not in "area base br col embed hr img input link meta param source track wbr".split():
            self.stack.append((tag, withdrawn(tag, dict(attrs))))

    def handle_endtag(self, tag):
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def check_parents(page, fragment):
    parser = Ancestors()
    parser.feed(page[:page.index(fragment)])
    if any(hidden for _, hidden in parser.stack):
        raise ValueError("Hidden or withdrawn Safety Net section")


def unsafe_markup(element, allowed):
    return any(t.tag not in allowed or withdrawn(t.tag, t.attrib) for t in element.iter())


def medicare(page, year):
    title = f"<h2>{year} Medicare Safety Nets thresholds</h2>"
    if VERIFIED not in page or "The threshold amounts are set each year from 1 January." not in page:
        raise ValueError("Unverified Medicare basis")
    raw, = re.findall(title + r"\s*(<table .*?</table>)", page, re.S)
    check_parents(page, raw)
    root = ET.fromstring(raw)
    if ([e.tag for e in root] != ["thead", "tbody"] or len(root[0]) != 1
            or withdrawn(root.tag, root.attrib) or withdrawn(root[1].tag, root[1].attrib)
            or unsafe_markup(root[0], ("thead", "tr", "th", "span", "strong"))
            or [e.tag for e in root[0][0]] != ["th"]*5 or [text(e) for e in root[0][0]] != COLUMNS
            or any("colspan" in t.attrib or "rowspan" in t.attrib for t in root.iter())):
        raise ValueError("Changed Medicare columns")
    labels = [text(r[0]) if len(r) else "" for r in root[1]]
    rows, skipped = [], []
    for i, (label, row) in enumerate(zip(labels, root[1]), 1):
        if (row.tag != "tr" or [e.tag for e in row] != ["td"]*5 or label not in GROUPS or labels.count(label) != 1
                or unsafe_markup(row, ("tr", "td", "strong", "a", "span"))
                or not re.fullmatch(THRESHOLD, text(row[1])) or tuple(map(text, row[2:])) != GROUPS[label]):
            skipped.append(f"Medicare row {i} (invalid or duplicate data or unsafe markup)")
            continue
        rows.append(dict(threshold=label, amount_aud=text(row[1]), group=text(row[2]), counts=text(row[3]),
                         benefit=text(row[4])))
    missing = [k for k in GROUPS if k not in {r["threshold"] for r in rows}]
    return rows, skipped, missing, VERIFIED


def pbs(page, year):
    intro = f"On 1 January {year}, the PBS Safety Net thresholds were updated to:"
    fragment, = re.findall(r"(<p>We calculate the PBS Safety Net.*?" + re.escape(BRAND) + r"</p>)", page, re.S)
    check_parents(page, fragment)
    root = ET.fromstring("<section>" + fragment + "</section>")
    if ([e.tag for e in root] != ["p", "p", "ul", "p", "ul", "p", "p", "ul", "p"]
            or any(withdrawn(e.tag, e.attrib) for e in root)
            or any(unsafe_markup(e, ("p", "a", "strong", "span")) for e in root if e.tag == "p")
            or text(root[0]) != "We calculate the PBS Safety Net in a calendar year. It usually resets at the "
                                "beginning of each year, 1 January."
            or text(root[1]) != intro or text(root[3]) != "Before you meet the threshold, each medicine will cost up to:"
            or text(root[5]) != CARD or text(root[6]) != "Your medicine will then either:"
            or any((e.tail or "").strip() for e in root)):
        raise ValueError("Changed PBS calendar year, limits or card conditions")
    rows, skipped = [], []
    lists = []
    for i, pattern in ((2, THRESHOLD), (4, CHARGE), (7, None)):
        group = root[i]
        if (group.text or "").strip() or any((e.tail or "").strip() for e in group):
            raise ValueError("Unexpected PBS list conditions")
        entries = {}
        for j, entry in enumerate(group, 1):
            value = text(entry).removesuffix(".")
            amount, _, patient = value.partition(" for ")
            expected = pattern or ("be free" if patient == PATIENTS[0] else "cost up to " + CHARGE)
            if (patient not in PATIENTS or patient in entries or entry.tag != "li"
                    or unsafe_markup(entry, ("li", "strong", "span")) or not re.fullmatch(expected, amount)):
                skipped.append(f"list {i} entry {j} (invalid or duplicate data or unsafe markup)")
                if patient in PATIENTS:
                    entries[patient] = ""
                continue
            entries[patient] = amount
        lists.append(entries)
    missing = []
    for patient in PATIENTS:
        threshold, before, after = [entries.get(patient, "") for entries in lists]
        if not (threshold and before and after):
            missing.append(patient)
            continue
        rows.append(dict(threshold="PBS Safety Net", group=patient, amount_aud=threshold,
                         before="up to " + before, after_with_card=after))
    return rows, skipped, missing, CARD + " " + BRAND


def lookup(args, url):
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
    if "</html>" not in page or re.search(r"""rel=['"]next|load more|\ufffd""", page, re.I):
        raise ValueError("Incomplete Safety Net page")
    stamp, = re.findall(r"Page last updated: (\d{1,2} \w+ \d{4})\.", page)
    modified, = re.findall(r'"dateModified": "([^"]+)"', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    page = page.replace("&nbsp;", " ")
    pattern = (r"On 1 January ([0-9]{4}), the PBS Safety Net thresholds were updated to:"
               if args.scheme == "pbs" else r"<h2>([0-9]{4}) Medicare Safety Nets thresholds</h2>")
    label, = re.findall(pattern, page)
    year = int(label)
    if (updated != datetime.strptime(modified, "%Y-%m-%dT%H:%M:%S%z").date()
            or updated > today or (updated.year, updated.month) < (year - 1, 12)):
        raise ValueError("Stale, future or inconsistent Safety Net page date")
    rows, skipped, missing, notice = (pbs if args.scheme == "pbs" else medicare)(page, year)
    if today.month == 1 and year == today.year - 1:
        notice = f"Warning: previous year ({year}) only. {today.year} thresholds unknown. " + notice
    elif today.month == 12 and year == today.year + 1:
        notice = f"Warning: {year} schedule not yet in effect. {today.year} thresholds unknown. " + notice
    elif year != today.year:
        raise ValueError("Schedule outside the annual changeover period")
    if not rows:
        raise ValueError("No verifiable thresholds in selected scheme")
    meta = provenance(url, OWNER, licence=CREDIT, latest_data=updated.isoformat())
    meta.update(scheme=args.scheme, calendar_year=year, returned=len(rows), total_expected=len(rows)+len(missing),
                partial=bool(skipped or missing), skipped=skipped, skipped_count=len(skipped), missing_groups=missing,
                currency="AUD", paging_complete=True, notice=notice)
    return result_envelope(rows, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--scheme", choices=["medicare", "pbs"], default="medicare")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        url = PBS if args.scheme == "pbs" else URL
        data = lookup(args, url)
    except (ValueError, ET.ParseError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify Safety Net thresholds: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))

    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, m["source_url"])
        print("{calendar_year} | updated {latest_data} | retrieved {retrieved_at} | {returned} of {total_expected} groups".format(**m))
        print("AUD.", m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped"], "Unknown groups", m["missing_groups"])
        for row in data["results"]:
            print("{threshold} | {group} | {amount_aud}".format(**row))
            if "benefit" in row:
                print(row["counts"], row["benefit"])
            else:
                print("Before", row["before"], "| With card", row["after_with_card"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
