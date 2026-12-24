#!/usr/bin/env python3
"""Read NSW boat and PWC licence or vessel registration fee tables."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.nsw.gov.au"
BASE = "https://www.nsw.gov.au/driving-boating-and-transport/"
PAGES = {
    "licence": BASE + "maritime-licences/boat-and-pwc-licences/licence-and-test-fees",
    "registration": BASE + "boating-and-marine/boat-and-vessel-registration/fees-and-concessions",
}
OWNER = "NSW Government"
RIGHTS = "© State of New South Wales. CC BY 4.0 with exceptions. For current information go to www.nsw.gov.au."
TABLES = {
    "licence": ("licences", "tests"),
    "registration": ("length", "type", "transfer", "personalised", "certificate", "boatcode"),
}
COLUMNS = {
    "licences": ["Item", "Boat", "PWC"], "tests": ["Item", "Cost"],
    "length": ["Vessel Length", "Fee", "Concession"], "type": ["Vessel Type", "Fee", "Concession"],
}
LABELS = {
    "licences": [f"{n}-year {kind}" for n in (1, 3, 5, 10) for kind in
                 ("licence (age 16 and above)", "concession licence or licence for people under the age of 16")]
                + ["Replacement licence"],
    "tests": ["Boat Licence Knowledge Test", "Boat Licence Knowledge Test and Personal Watercraft (PWC) Knowledge Test",
              "Personal Watercraft (PWC) Knowledge Test only (when upgrading to PWC licence)"],
    "type": ["PWC", "Barge - Unpowered"],
    "transfer": ["Transfer of vessel registration other than to a dealer (provided vessel has current registration status)",
                 "Transfer of vessel registration to a dealer in vessels for sale"],
    "personalised": ["Personalised registration",
                     "Reserve personalised registration (for example, to transfer your personalised registration to another vessel)"],
    "certificate": ["Replacement certificate"],
    "boatcode": ["Affix new HIN", "HIN verification", "New Agent Establishment Fee",
                 "HIN Plates – set of 20", "HIN Certificates – pad of 50", "Transfer of Boatcode Agency"],
}
AMOUNT = r"\$[1-9]\d{0,2}(?:,\d{3})*(?:\.\d{2})?"
NOTE = ("AUD. NSW calendar dates. Published fees only. No eligibility assessment. "
        "Some registration concessions differ from the general percentage wording. "
        "Retain the printed figures and check discrepancies with Transport for NSW.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Unexpected fee schedule")


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def elements(tag, raw):
    found = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", raw, re.S)
    require(found and len(found) == len(re.findall(rf"<{tag}\b", raw)) == raw.count(f"</{tag}>"))
    return found


def check_lengths(labels):
    require(labels[0] == "Up to 3.00m" and labels[-1] == "Maximum fee")
    previous = Decimal("3.00")
    for band in labels[1:-1]:
        low, high = re.fullmatch(r"(\d+\.\d\d)\s*-\s*(\d+\.\d\d)m", band).groups()
        require(Decimal(low) == previous + Decimal("0.01") and Decimal(high) == previous + Decimal("0.50"))
        previous = Decimal(high)
    require(previous >= Decimal("30.50"))


def read_table(key, raw):
    require(not re.search(r"rowspan|colspan|<img|<script", raw, re.I))
    head, = elements("thead", raw)
    body, = elements("tbody", raw)
    title, = elements("tr", head)
    columns = [text(x) for x in elements("th", title)]
    require(columns == COLUMNS.get(key, ["Type", "Amount"]) and text(head) == " ".join(columns))
    rows = elements("tr", body)
    require(elements("tr", raw) == [title, *rows] and text(raw) == text(head + " " + body)
            and text(body) == text(" ".join(rows)))
    results = []
    for row in rows:
        cells = [text(x) for x in elements("td", row)]
        require(len(cells) == len(columns) and text(row) == " ".join(cells))
        label, *prices = cells
        suffix = ""
        if key == "tests" and " and Personal Watercraft" in label:
            suffix = r" \(combined fee for both tests\)"
        elif key == "boatcode" and "HIN" in label and label in LABELS[key][:2]:
            suffix = r" \(incl GST\)"
        require(all(re.fullmatch(AMOUNT + suffix, price) for price in prices))
        results.append(dict(table=key, item=label, amounts_aud=dict(zip(columns[1:], prices))))
    labels = [r["item"] for r in results]
    if key == "length":
        check_lengths(labels)
    else:
        require(labels == LABELS[key])
    return results


def parse(page, schedule, today):
    require(page.count("</html>") == 1 and "\ufffd" not in page
            and not re.search(r"""rel=['"]next|class="[^"]*pagin""", page, re.I))
    modified, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    require(f'name="dcterms.modified" content="{modified}"' in page)
    require(datetime.strptime(modified, "%Y-%m-%d").date() <= today)
    tables = elements("table", page)
    keys = TABLES[schedule]
    notes = {}
    if schedule == "licence":
        require("<h1>Fees for boat or PWC licence</h1>" in page)
        raw_date, = re.findall(r"These fees are effective (1 July \d{4})", page)
        require("They include GST where relevant." in page)
        notes["licence_terms"] = "These fees are effective " + raw_date + ". They include GST where relevant."
    else:
        require("<h1>Fees and concessions for boat and vessel registration</h1>" in page)
        raw_date, = re.findall(r"<h2>Vessel registration</h2><p><strong>Effective (1 July \d{4})</strong>", page)
        intro, = re.findall(r"<h2>Registration and renewal fees and concessions</h2>(.*?)<h2>Vessel registration", page, re.S)
        terms = text(intro).split("Renewal payments")[0].strip()
        require("12-month registration" in terms and "GST" in terms and "rounded" in terms)
        transfer, = re.findall(r"<h2>Transfer registration</h2><p>(.*?)</p>", page, re.S)
        travel, = re.findall(r"<p>(The Boatcode Agent may charge [^<]+)</p>", page)
        require("within" in text(transfer) and "days" in text(transfer) and "travel" in travel)
        notes.update(registration_terms=terms, transfer_note=text(transfer), boatcode_note=travel,
                     date_scope="Effective date given for vessel registration. Separate effective dates for "
                                "transfer, personalised, certificate and Boatcode fees unknown.")
    effective = datetime.strptime(raw_date, "%d %B %Y").date()
    require(effective <= today < effective.replace(year=effective.year + 1))
    concession, = re.findall(r"(Concession holders get .*?impairment points\.)</li></ul></li></ul>", page, re.S)
    require("Pensioner Concession Card" in concession and "DVA Gold card" in concession)
    notes.update(concession_text=text(concession), latest_data=modified, effective_from=effective.isoformat())
    rows = [r for key, raw in zip(keys, tables, strict=True) for r in read_table(key, raw)]
    return rows, notes


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("schedule", choices=PAGES)
    parser.add_argument("--table", choices=TABLES["licence"] + TABLES["registration"])
    parser.add_argument("--json", action="store_true")
    meta = provenance(PAGES["licence"], OWNER, licence=RIGHTS)
    meta.update(notice=NOTE)
    try:
        args = parser.parse_args(argv)
        meta["source_url"] = PAGES[args.schedule]
        if args.table and args.table not in TABLES[args.schedule]:
            raise Invalid("Choose a table in this schedule: " + ", ".join(TABLES[args.schedule]))
        page = nzfetch.fetch_text(meta["source_url"], allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
        now = datetime.now(timezone.utc)
        rows, notes = parse(page, args.schedule, now.astimezone(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if not args.table or r["table"] == args.table]
        meta.update(notes, total=len(rows), returned=len(selected), paging_complete=True,
                    retrieved_at=now.isoformat().replace("+00:00", "Z"))
        result = result_envelope(selected, meta)
    except Invalid as exc:
        result = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        result = error_envelope(3, "Missing NSW time zone", meta)
    except nzfetch.FetchError as exc:
        result = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                                f"Network failure: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, AttributeError, OverflowError):
        result = error_envelope(6, "Cannot verify NSW fee tables, conditions or annual fee period", meta)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, RIGHTS, meta["source_url"])
        print("{returned} of {total} rows · effective {effective_from} · modified {latest_data} · "
              "retrieved {retrieved_at}".format(**meta))
        print(NOTE)
        for key, value in notes.items():
            if key not in ("latest_data", "effective_from"):
                print(key.replace("_", " "), value)
        for row in selected:
            print(row["table"], row["item"], *(f"{k} {v}" for k, v in row["amounts_aud"].items()), sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
