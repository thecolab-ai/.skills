#!/usr/bin/env python3
"""Read Building Commission NSW licence and practitioner fee tables."""
import html
import unicodedata
import argparse
from datetime import date, datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

BASE = ("https://www.nsw.gov.au/business-and-economy/licences-and-credentials/"
        "building-and-trade-licences-and-registrations/assessment-process-and-time-frames/fees-for-")
PAGES = {"licences": BASE + "licences-and-certificates", "registration": BASE + "registration"}
OWNER = "Building Commission NSW"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0, reformatted."
COMPONENTS = ("processing component", "fixed component")
REGISTRATION_SECTIONS = {
    "New registration": "Applying for a new registration",
    "Vary a registration": "Fees for varying your registration",
    "Renewal": "Renewing or restoring a registration",
    "Restoration": "Renewing or restoring a registration",
}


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


def clean(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def cells(row):
    fields = re.findall(r"<(t[dh])([^>]*)>(.*?)</\1>", row, re.S)
    if not fields or len(fields) != len(re.findall(r"<t[dh]\b", row)):
        raise ValueError("unreadable cells")
    if any(attrs.strip() for _, attrs, _ in fields):
        if len(fields) != 2 or fields[0][1] or fields[1][1].strip() != 'colspan="3"':
            raise ValueError("unexpected merged cells")
    return [clean(s) for _, _, s in fields]


def table_data(table, topic, section, applicant, note, number, skipped, actions):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) < 2 or len(rows) != len(re.findall(r"<tr\b", table)):
        raise ValueError("missing fee rows")
    column, *terms = cells(rows[0])
    normalized = [t.lower().replace(" ", "") for t in terms]
    expected = [f"{n}yearfee($)" if topic == "licences" else f"{n}-yearfee" for n in (1, 3, 5)]
    if not column or normalized not in (expected, ["fee($)"], ["fee(non-refundable)"]):
        raise ValueError("unrecognised fee headings")
    if topic == "registration":
        # Only the renewal and restoration tables share an action heading.
        if REGISTRATION_SECTIONS.get(column) != section or applicant or column in actions:
            raise ValueError(f"unverified registration heading for {column}")
        actions.add(column)
    elif section == "New application":
        if {"Individual": "Licence type", "Company": "Company licences",
                "Partnership": "Partnership licences"}.get(applicant) != column:
            raise ValueError("applicant heading and fee table disagree")
    elif section == "Renewal or restoration":
        if applicant not in ("Individual - renewal", "Individual - restoration",
                             "Companies and partnerships - renewal", "Companies and partnerships - restoration"):
            raise ValueError("unverified renewal or restoration heading")
    elif not (section.startswith("Adding ") or section == "Replacement" or "section 131" in section):
        raise ValueError("unverified licence section")
    split = topic == "licences" and (len(terms) == 3 or section == "Replacement")
    conflict = ("a building category" in note.lower() and
                "adding a trade" in column.lower())
    # One contractor total and its two components form an indivisible record.
    # A broken row must never shift the components onto the next licence.
    i = 1
    while i < len(rows):
        start = i
        i += 1
        if split:
            while i < len(rows) and "component" in clean(rows[i]).lower():
                i += 1
        try:
            label, *values = cells(rows[start])
            if not label or label.lower() in COMPONENTS:
                raise ValueError("missing licence type")
            if topic == "licences" and section.startswith("Adding "):
                # Each applicant heading covers two tables. Check both against
                # their own column and item so a missing heading cannot leak.
                corporate = label.startswith(("Company ", "Partnership "))
                expected_applicant = "Company or partnership" if corporate else "Individual"
                suffix = "to a licence" if corporate else "to a licence or certificate"
                if applicant != expected_applicant or not column.endswith(suffix):
                    raise ValueError("unverified applicant for category addition")
            shared = len(terms) == 3 and 'colspan="3"' in rows[start]
            if shared and topic != "registration":
                raise ValueError("unexpected shared fee")
            components = {}
            if split:
                for raw in rows[start+1:i]:
                    name, *amounts = cells(raw)
                    if name.lower() in components:
                        raise ValueError("repeated component")
                    components[name.lower()] = amounts
                if tuple(components) != COMPONENTS:
                    raise ValueError("incomplete breakdown")
            for amounts in [values, *components.values()]:
                if (len(amounts) != (1 if shared else len(terms))
                        or not all(re.fullmatch(r"\$?\d+(?:\.\d{2})?|n/a|-", a) for a in amounts)):
                    raise ValueError("missing or changed fee")
            yield dict(section=section, applicant=applicant, category=column, item=label,
                       columns=terms, fees=values, spans_all_terms=shared, components=components,
                       note=note, warning="Caption says building but table says trade or specialist. Verify with issuer."
                       if conflict else None)
        except ValueError as exc:
            skipped.append(f"table {number}, row {start} ({clean(rows[start])[:65]}): {exc}")


def practitioner_classes(tail):
    """Only nested lists identify subclasses of a fee table label."""
    groups = {}
    for heading, items in re.findall(
            r'<li>\s*<a\b[^>]*></a>([^<]+)<ul>(.*?)</ul>\s*</li>', tail, re.S):
        key = plain(clean(heading).rstrip(":"))
        names = [clean(item) for item in re.findall(r"<li>(.*?)</li>", items, re.S)]
        if (key in groups or not names or not all(names) or len(names) != items.count("<li>")
                or len(names) != items.count("</li>")):
            raise ValueError("unreadable practitioner class list")
        groups[key] = names
    if groups.keys() != {"building practitioner other classes", "design practitioner other classes",
                         "design practitioner architectural and engineering classes"}:
        raise ValueError("unrecognised practitioner class groups")
    return groups


def parse(page, topic, today):
    if (not page.rstrip().endswith("</html>") or "\ufffd" in page
            or re.search(r"""\brel\s*=\s*(?:['"][^'"]*\bnext\b|next\b)|[?&]page=""", page, re.I)
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [PAGES[topic]]):
        raise ValueError("incomplete, paged or unexpected document")
    revised, = re.findall(r'"dateModified":\s*"([^"]+)"', page)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    pieces = re.split(r"(<table\b.*?</table>)", main, flags=re.S)
    if len(pieces) // 2 != main.count("<table") or len(pieces) < 3:
        raise ValueError("missing or incomplete tables")
    if topic == "registration" and len(pieces) // 2 != len(REGISTRATION_SECTIONS):
        raise ValueError("registration table set changed")
    intro = clean(pieces[0])
    period, = re.findall(r"Fees for July \d{4} - June \d{4}", intro)
    year = today.year if today.month >= 7 else today.year - 1
    start = int(period.split()[3])
    if start > year or period != f"Fees for July {start} - June {start+1}" or date.fromisoformat(revised) > today:
        raise ValueError("inconsistent or future fee schedule")
    marker = "New application" if topic == "licences" else "Applying for a new registration"
    conditions = intro[intro.index(period):intro.index(marker)]
    if "not refundable" not in conditions:
        raise ValueError("missing refund conditions")
    rows, skipped = [], []
    actions = set()
    section = applicant = renewal = ""
    for number, (before, table) in enumerate(zip(pieces[::2], pieces[1::2]), 1):
        headers = list(re.finditer(r"<h([23])\b[^>]*>(.*?)</h\1>", before, re.S))
        for h in headers:
            if h[1] == "2":
                section, applicant = clean(h[2]), ""
            else:
                applicant = clean(h[2])
        if not headers and topic == "licences" and not section.startswith("Adding "):
            raise ValueError("missing applicant heading")
        if not section or (topic == "licences" and not applicant and
                           section != "Replacement" and "section 131" not in section):
            raise ValueError("missing table context")
        note = clean(before[headers[-1].end():] if headers else before)
        if "Renewal applications must" in clean(before):
            renewal, = re.findall(r"Renewal applications must.*?renewals and restorations\s*\.", clean(before))
        rows.extend(table_data(table, topic, section, applicant, note, number, skipped, actions))
    if not rows or not renewal:
        raise ValueError("missing readable fees or renewal conditions")
    class_warning = None
    if topic == "registration":
        tail = pieces[-1]
        if not re.search(r"practitioner classes|<ul\b", tail, re.I):
            groups = {}
            class_warning = "Practitioner class lists missing. Only fee table labels could be searched."
        else:
            groups = practitioner_classes(tail)
        for row in rows:
            label = plain(row["item"])
            row["classes"] = next((names for group, names in groups.items() if label.startswith(group)), [])
    if start < year:
        conditions = "Stale fee year. Current charges unknown. " + conditions
    return rows, dict(latest_data=revised, fee_period=period, conditions=conditions.strip(),
                      renewal_conditions=renewal, tables=len(pieces)//2, skipped=skipped,
                      skipped_count=len(skipped), partial=bool(skipped or class_warning),
                      class_warning=class_warning)


def matches(row, query):
    # Shared renewal/restoration and category addition headings are ambiguous.
    fields = [row["item"], row["applicant"], row["category"], *row.get("classes", [])]
    if (row["section"] not in ("Renewal or restoration", REGISTRATION_SECTIONS["Renewal"])
            and not row["section"].startswith("Adding ")):
        fields.append(row["section"])
    return any(query in plain(field) for field in fields)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("schedule", choices=PAGES)
    parser.add_argument("--match", help="substring of item, applicant, action or practitioner class")
    parser.add_argument("--json", action="store_true")
    url = PAGES["licences"]
    try:
        args = parser.parse_args(argv)
        url = PAGES[args.schedule]
        query = plain(args.match)
        if args.match is not None and not query:
            raise Invalid("Enter an item, applicant, action or class")
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.nsw.gov.au"}, timeout=16, max_bytes=600000)
        if final != url:
            raise ValueError("unexpected fee schedule redirect")
        rows, info = parse(raw.decode("utf-8"), args.schedule, datetime.now(ZoneInfo("Australia/Sydney")).date())
        found = [r for r in rows if matches(r, query)]
        if not found:
            if info["partial"]:
                details = [info["class_warning"] or "", *info["skipped"]]
                raise ValueError("No verified match. " + " ".join(details).strip())
            raise Invalid("No matching fee item, applicant, action or class")
        meta = provenance(url, OWNER, licence=CREDIT)
        meta.update(**info, currency="AUD", timezone="Australia/Sydney", returned=len(found),
                    total=len(rows)+len(info["skipped"]), paging_complete=True)
        return result_envelope(found, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify building fees: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], CREDIT)
        print("{fee_period} | AUD | NSW local dates | updated {latest_data} | retrieved {retrieved_at}".format(**m))
        print("{returned}/{total} items from {tables} tables".format(**m))
        print(m["conditions"], m["renewal_conditions"])
        if m["class_warning"]:
            print(m["class_warning"])
        if m["skipped"]:
            print("Partial, skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["section"], row["applicant"], row["category"], row["item"], sep=" | ")
            if row.get("classes"):
                print("Classes", *row["classes"], sep=" | ")
            print(row["note"], row["warning"] or "")
            print(*row["columns"], sep=" | ")
            print("Single cell across terms" if row["spans_all_terms"] else "Fee", *row["fees"], sep=" | ")
            for name, amounts in row["components"].items():
                print(name, *amounts, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
