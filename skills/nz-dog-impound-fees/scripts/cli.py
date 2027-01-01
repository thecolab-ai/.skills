#!/usr/bin/env python3
"""Read one NZ council's dog impound and sustenance fees."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "upper-hutt": ("Upper Hutt City Council",
                   "https://www.upperhutt.govt.nz/council/fees-and-charges/Animal-management"),
    "whangarei": ("Whangārei District Council",
                  "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Animal-Fees"),
    "tasman": ("Tasman District Council",
               "https://www.tasman.govt.nz/my-property/animal-control/dog-control-and-ownership"),
}


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete or changed dog impounding schedule. Fees unknown.")


HIDDEN = re.compile(r"display\s*:\s*none|\bhidden\b|visibility\s*:\s*collapse", re.I)


def table_rows(table):
    require(not any(HIDDEN.search(tag) for tag in re.findall(r"<(?:table|thead|tbody|tfoot)\b[^>]*>", table)))
    rows = []
    for row in re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        if (len(cells) != len(re.findall(r"<t[dh]\b", row)) or len(cells) != len(re.findall(r"</t[dh]>", row))
                or HIDDEN.search(row) or re.search(r"<(?:s|strike|del)\b|line-through", row, re.I)):
            rows.append([clean(cells[0]) if cells else "", None])
        else:
            rows.append([clean(cell) for cell in cells])
    require(rows and len(rows) == table.count("<tr") == table.count("</tr>"))
    return rows


def parse(page, council, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and not re.search(r"""\srel\s*=\s*(?:next\b|["']\s*(?:[^"'\s]+\s+)*next(?=["'\s]))""", page, re.I))
    current = today.year - (today.month < 7)
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    require(len(tables) == page.count("<table") == page.count("</table>"))
    if council == "whangarei":
        # Stock rates use similar headings. Identify the dog table by its summary.
        summary = r"""<table\b[^>]*\ssummary=["'][^"']*\brelated to dog management\b[^"']*["']"""
        table, = [t for t in tables if re.match(summary, t)]
    else:
        marker = {"upper-hutt": "Dog impounding", "tasman": "Dog Control Fees"}[council]
        table, = [t for t in tables if marker in clean(t)]
    header, *rows = table_rows(table)
    require(header and all(header))
    intro = clean(page.split("<table", 1)[0])
    source = intro if council == "whangarei" else " ".join(header)
    pattern = r"(20[0-9]{2})-\d{2} financial year" if council == "whangarei" else r"(20[0-9]{2})"
    published = re.search(pattern, source)
    require(published)
    year = int(published[1])
    period = f"{year}/{year + 1}"
    excluded = set()
    if council == "upper-hutt":
        require(header == [f"Dog impounding {year}– {year + 1}"]
                and f"GST inclusive and are effective from 1 July {year}." in intro
                and "the actual costs will be charged" in intro)
        labels = [f"{n} impounding during the year ({n.lower()} during a 12 month period)"
                  for n in ("First", "Second", "Third")]
        labels += ["Seizure fee", "Pound sustenance and care fee per day", "Transport to pound"]
        excluded = {"Replacement discs", "Micro-chipping",
                    "Administration fee for a permit to keep more than two dogs on a property"}
        note = "GST inclusive. Higher actual costs are charged. No fourth rate stated."
    elif council == "whangarei":
        require(header == ["Other charge", "Current fee"]
                and f"{year}-{str(year + 1)[-2:]} financial year" in intro
                and "GST inclusive (unless otherwise stated)" in intro)
        labels = ["First impound", "Second impound", "Third or any subsequent impound", "Dog sustenance fee per day"]
        note = "GST inclusive unless otherwise stated. Repeat period unknown."
    else:
        period = f"From 1 July {year}"
        require(header == ["Dog Control Fees", f"Charges from 1 July {year} incl. GST"])
        start = rows.index(["Impounding Fees Fees and charges as per S68 DCA"]) + 1
        end = rows.index(["Micro-chipping Fees and charges as per S69A DCA"])
        rows = rows[start:end]
        labels = ["1st impounding", "2nd impounding", "3rd impounding", "Sustenance"]
        excluded = {"Drop Off or Pick Up Fee (where dogs are not impounded)", "Fee for the euthanizing of impounded dogs"}
        note = "GST inclusive. Sustenance time unit and repeat period unknown. No fourth rate stated."
    counts = Counter(row[0] for row in rows if row)
    # Anchor the layout on the impound labels, independently of any prices.
    require(sum(label in counts for label in labels[:3]) >= 2)
    fees, skipped = [], []
    for pos, row in enumerate(rows, 1):
        label = row[0] if row else ""
        if label in excluded:
            continue
        if label not in labels:
            reason = "unrecognised charge"
        elif counts[label] > 1:
            reason = "duplicate charge"
        elif len(row) != 2 or not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", row[1] or ""):
            reason = "unverified amount or cells"
        else:
            fees.append({"charge": label, "fee_nzd": row[1]})
            continue
        skipped.append(dict(row=pos, charge=label or f"Row {pos}", reason=reason))
    require(fees)
    missing = [label for label in labels if label not in counts]
    if skipped or missing:
        note = note.replace(" No fourth rate stated.", "") + " Incomplete schedule. Unverified fees unknown."
    if year != current:
        note += " Schedule outside the current July year. Current fees unknown."
    return period, fees, note, skipped, missing


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=lambda s: plain(s).replace(" ", "-"))
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["upper-hutt"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        body, _, final = nzfetch.fetch_bytes(
            url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000, expect_json=False)
        if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Unexpected redirect to a different page")
        page = body.decode("utf-8", "replace")
        period, fees, note, skipped, missing = parse(page, args.council, datetime.now(NZ).date())
        meta = provenance(url, owner, latest_data=period, licence=f"© {owner}. Personal non-commercial use.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees) + len(skipped), returned=len(fees),
                    partial=bool(skipped or missing), skipped_count=len(skipped), skipped=skipped, missing=missing,
                    paging_complete=True, conditions=note, scope="Impounding and care, plus listed seizure and transport. Other fees may apply.")
        return result_envelope(fees, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify dog impound fees: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m["latest_data"], "(NZ)")
        print(m["returned"], "fees in NZD.", m["scope"], m["conditions"])
        if m["partial"]:
            print("Skipped", m["skipped_count"], m["skipped"], "Missing", m["missing"])
        for row in data["results"]:
            print(row["charge"], row["fee_nzd"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
