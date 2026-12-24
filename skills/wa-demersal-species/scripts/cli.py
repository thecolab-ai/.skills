#!/usr/bin/env python3
"""Read the West Coast demersal closure species table published by WA DPIRD."""
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.dpird.wa.gov.au"
URL = ("https://" + HOST + "/environment-and-sustainability/sustainable-fisheries/"
       "demersal-scalefish-resources/demersal-closure-species/")
OWNER = "WA Department of Primary Industries and Regional Development"
AWST = timezone(timedelta(hours=8), "AWST")
DELETED = re.compile(r"<(?:del|s|strike)\b|line-through", re.I)
NOTE = ("Examples only. Text matches include exclusions and cross-references. No inference about "
        "fishing permission, species identification or live status. Page metadata may lag the wording. "
        "Currency and exact reopening date unknown. WA uses AWST (UTC+08:00).")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def lines(fragment):
    # Inline spelling markup splits words such as chinaman and Plectropomus.
    fragment = re.sub(r"</?(?:p|ul|li|br)\b[^>]*>", "\n", fragment, flags=re.I)
    text = unescape(re.sub(r"<[^>]*>", "", fragment))
    if "\ufffd" in text:
        raise ValueError("Unreadable text")
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def fold(text):
    return " ".join(text.casefold().replace("’", "'").split())


def group(row):
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
    if (len(cells) != 2 or row.count("<td") != 2 or row.count("</td>") != 2
            or re.search(r"rowspan|colspan", row, re.I)):
        raise ValueError("Changed table columns")
    if DELETED.search(row):
        raise ValueError("Deleted species text")
    primary, additional = map(lines, cells)
    if not primary or len(primary) > 2:
        raise ValueError("Changed species label")
    items = re.findall(r"<li\b[^>]*>(.*?)</li>", cells[1], re.S)
    if (len(items) != cells[1].count("<li") or any(not lines(item) for item in items)
            or bool(items) != bool(additional) or ("*" in primary[0] and not items)):
        raise ValueError("Incomplete additional species list")
    return dict(key_species_or_group=primary[0], qualification=primary[1] if len(primary) == 2 else None,
                additional_species=additional)


def parse(page, today):
    if (page.count("</html>") != 1 or page.count("<table") != 1
            or re.search(r'rel=["\x27]next|class="pagination|>\s*Load more', page, re.I)):
        raise ValueError("Incomplete or paged list")
    modified, = re.findall(r'property="article:modified_time" content="([^"]+)"', page)
    stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    if not stamp.tzinfo or stamp.astimezone(AWST).date() > today:
        raise ValueError("Unexpected page timestamp")
    notice, = re.findall(r"<h2>West Coast demersal scalefish recreational fishing dates</h2>\s*"
                         r"<p>(.*?)</p>", page, re.S)
    if DELETED.search(notice):
        raise ValueError("Deleted closure wording")
    closure, = lines(notice)
    end = re.fullmatch(r"Boat-based recreational fishing for demersal scalefish will remain closed "
                       r"until (?:Spring|Summer|Autumn|Winter) (\d{4})\.", closure, re.I)
    if not end or int(end[1]) < today.year:
        raise ValueError("Changed or expired closure wording")
    (head, body, foot), = re.findall(r"(<table\b[^>]*>\s*<thead>.*?)</thead>\s*<tbody>(.*?)</tbody>\s*</table>\s*<p>(.*?)</p>",
                                    page, re.S)
    if DELETED.search(head) or DELETED.search(foot):
        raise ValueError("Deleted heading or family condition")
    if lines(head) != ["Key species or group", "Additional species"]:
        raise ValueError("Changed species table heading")
    note, = lines(foot)
    if not note.startswith("*Additional species") or "West Coast bioregion" not in note or not note.endswith("."):
        raise ValueError("Missing or incomplete family conditions")
    records = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    if not records or len(records) != body.count("<tr") or len(records) != body.count("</tr>"):
        raise ValueError("Incomplete species table")
    rows, skipped = [], []
    for pos, record in enumerate(records, 1):
        try:
            rows.append(group(record))
        except ValueError as exc:
            label = lines(record.replace("\ufffd", "?"))
            skipped.append(dict(row=pos, label=label[0] if label else None, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable species rows")
    return rows, dict(latest_data=modified, closure_wording=closure, family_note=note, note=NOTE,
                      total=len(records), skipped_count=len(skipped), skipped=skipped, partial=bool(skipped),
                      paging_complete=True)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="part of a species, family or group label")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold(args.query or "")
        if args.query is not None and not term:
            raise Invalid("Enter nonblank search text")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=700000)
        rows, info = parse(page, datetime.now(AWST).date())
        selected = []
        for row in rows:
            labels = [row["key_species_or_group"], row["qualification"], *row["additional_species"]]
            matches = [label for label in labels if label and term and term in fold(label)]
            if matches or not term:
                selected.append(dict(**row, matching_labels=matches))
        meta = provenance(URL, OWNER, licence="© DPIRD. Commercial reuse requires prior written permission.")
        meta.update(**info, returned=len(selected))
        if not selected:
            return error_envelope(6 if info["partial"] else 2,
                                  "No text match in readable rows. The list is not exhaustive. "
                                  "Absence does not imply permission.", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Species list unavailable. {exc}", provenance(URL, OWNER),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify species list. {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], m.get("skipped") or "", file=sys.stderr)
    else:
        print(OWNER, URL, "page modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "groups.", NOTE)
        print(m["closure_wording"])
        print(m["family_note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["key_species_or_group"], row["qualification"] or "")
            if row["matching_labels"]:
                print("Text matches:", " | ".join(row["matching_labels"]))
            if row["additional_species"]:
                print(" | ".join(row["additional_species"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
