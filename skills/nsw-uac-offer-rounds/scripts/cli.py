#!/usr/bin/env python3
"""Read undergraduate application deadlines and offer dates from UAC."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "uac.edu.au"
URL = f"https://{HOST}/current-applicants/undergraduate-applications-and-offers"
OWNER = "Universities Admissions Centre (NSW & ACT)"
CREDIT = "© UAC and contributing institutions. Written permission required except permitted uses."
ZONE = "Australia/Sydney"
NOTICE = ("UAC undergraduate schedule in Sydney time. Includes past dates. Institutions and "
          "courses can have separate deadlines and may not participate in every round. "
          "No individual application or offer information.")
HEADINGS = ["Offer round", "Apply and pay by 11.59pm on", "Upload PDF documents by 11.59pm on",
            "Change preferences by 11.59pm on", "Offers released at 7.30am on"]
WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|line-through|\shidden\b|display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|rowspan|colspan", re.I)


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


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def timestamp(value, release, zone):
    dt = datetime.strptime(value, "%a %d %b %Y")
    if dt.strftime("%a") != value[:3]:
        raise ValueError("Weekday differs from date")
    return dt.replace(hour=7 if release else 23, minute=30 if release else 59, tzinfo=zone)


def parse_row(row, years, zone):
    if (WITHDRAWN.search(row) or row.count("<th") != 1 or row.count("<td") != 4
            or not re.fullmatch(r"<tr\b[^>]*>\s*<th\b[^>]*>.*?</th>(?:\s*<td\b[^>]*>.*?</td>){4}\s*</tr>", row, re.S)):
        raise ValueError("Changed or withdrawn offer row")
    label, *values = [clean(v) for v in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", row, re.S)]
    match = re.fullmatch(r"([A-Z][a-z]+ Round [1-9]\d*)((?:[: (].*)?)", label)
    if not match or "\ufffd" in label:
        raise ValueError("Unknown round label")
    final = values[0].endswith("*")
    values[0] = values[0].removesuffix("*")
    apply, upload, change, release = [timestamp(v, i == 3, zone) for i, v in enumerate(values)]
    if (not apply <= upload <= change < release or str(apply.year) not in years
            or str(release.year) != years[0 if release.month >= 4 else 1]
            or release.strftime("%B") != label.split()[0]):
        raise ValueError("Inconsistent dates")
    return dict(round=match[1], label=label, apply_and_pay_by=apply.isoformat(),
                upload_pdf_by=upload.isoformat(), change_preferences_by=change.isoformat(),
                offers_released=release.isoformat(), final_semester_one_application=final)


def parse(page, now):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("<!--" in page or page.count("</html>") != 1 or page.count("<table") != 1 or page.count("</table>") != 1
            or re.search(r"""\brel\s*=\s*(?:"[^"]*\bnext\b[^"]*"|'[^']*\bnext\b[^']*'|next\b)"""
                         r"|pagination|>\s*Load more", page, re.I)):
        raise ValueError("Incomplete or paginated offer schedule")
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    section, = re.findall(r"(<details\b[^>]*>(?:(?!</details>).)*?<table\b.*?)</details>", page, re.S)
    header, start, body, _, footer = re.split(r"(<tbody\b[^>]*>|</tbody>)", section)
    years, = re.findall(r"Application and offer dates for (\d{4}) and (\d{4})", clean(header))
    headings = [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)]
    note = ("All times indicated are based on Sydney time. * This is the final closing date "
            f"to apply for courses starting semester 1, {years[1]}.")
    if (clean(title) != "Undergraduate applications, offers and key dates" or headings != HEADINGS
            or clean(footer) != note or WITHDRAWN.search(header + start + footer) or "<td" in header + footer
            or int(years[1]) != int(years[0]) + 1 or now.year < int(years[0])):
        raise ValueError("Changed cycle, headings, times or footnote")
    raw = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    if (not raw or len(raw) != body.count("<tr") or len(raw) != body.count("</tr>")
            or sum(r.count("<td") for r in raw) != body.count("<td")):
        raise ValueError("Incomplete offer rows")
    parsed, skipped = [], []
    for pos, row in enumerate(raw, 1):
        try:
            parsed.append((pos, parse_row(row, years, now.tzinfo)))
        except ValueError as exc:
            label = re.search(r"<th\b[^>]*>(.*?)</th>", row, re.S)
            skipped.append(dict(position=pos, row=clean(label[1]) if label else None, reason=str(exc)))
    counts = Counter(item["round"] for _, item in parsed)
    rows = []
    for pos, item in parsed:
        if counts[item["round"]] > 1:
            skipped.append(dict(position=pos, row=item["label"], reason="Duplicate offer round"))
        else:
            rows.append(item)
    if not rows:
        raise ValueError("No verifiable current schedule")
    marked = [r for r in rows if r["final_semester_one_application"]]
    if (not marked and not skipped) or (marked and (marked != rows[-1:] or marked[0]["offers_released"][:4] != years[1])):
        raise ValueError("Unclear final semester one application marker")
    return "-".join(years), rows, skipped


def matches_round(row, term):
    if not term:
        return True
    month, _, number = plain(row["round"]).split()
    year = row["offers_released"][:4]
    # Match the release year, not the year of an earlier application deadline.
    names = {month, month[:3]}
    if month == "september":
        names.add("sept")
    label = plain(row["label"])
    aliases = {label}
    for name in names:
        aliases.update((name, f"{name} round {number}", f"{name} r{number}"))
    if re.search(r": main offer round\b", label):
        aliases.add("main offer round")
    return term in aliases or term.removesuffix(f" {year}") in aliases


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--round", help="Month or round, optionally with release year, e.g. Jan Round 1 2027")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        term = plain(args.round or "")
        if args.round is not None and not term:
            raise Invalid("Enter a month or round name")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=20,
                                             max_bytes=600000, expect_json=False)
        if final != URL:
            raise ValueError("Unexpected schedule redirect")
        page = body.decode("utf-8")
        now = datetime.now(ZoneInfo(ZONE))
        cycle, rows, skipped = parse(page, now)
        matches = [r for r in rows if matches_round(r, term)]
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=cycle)
        meta.update(total=len(rows)+len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, notice=NOTICE,
                    timezone=ZONE)
        # Only report this restriction when the page actually states it.
        visible = re.sub(r"<!--.*?-->", "", page, flags=re.S)
        visible = re.sub(r"<(s|strike|del|script|style)\b[^>]*>.*?</\1>", "", visible, flags=re.S | re.I)
        for paragraph in re.findall(r"<p\b[^>]*>.*?</p>", visible, re.S):
            if WITHDRAWN.search(paragraph):
                continue
            rule = clean(paragraph)
            if "unable to change your preferences" in rule and "release of offers" in rule:
                meta["notice"] += " " + rule
                break
        if max(r["offers_released"][:10] for r in rows) < now.date().isoformat():
            meta["notice"] += " All listed offer dates have passed. Current schedule unknown."
        if not matches and skipped:
            return error_envelope(6, "Skipped rounds may match the filter.", meta)
        if not matches:
            return error_envelope(2, "No matching readable undergraduate offer round", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Cannot fetch UAC schedule. {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify UAC schedule ({exc})", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if m.get("partial"):
            print("Unknown entries", m["skipped"], file=sys.stderr)
    else:
        print("{licence}\n{source_url}\nCycle {latest_data} | retrieved {retrieved_at} | {returned} of {total}".format(**m))
        print(m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print("{label} | apply and pay by {apply_and_pay_by} | upload PDFs by {upload_pdf_by} | "
                  "change preferences by {change_preferences_by} | offers {offers_released}".format(**r))
            if r["final_semester_one_application"]:
                print("Final application closing date for semester 1", r["offers_released"][:4], r["apply_and_pay_by"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
