#!/usr/bin/env python3
"""Read one NZ council's vehicle crossing fees."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "waitaki": ("Waitaki District Council",
        "https://www.waitaki.govt.nz/Services/Fees-and-Charges/Roads-and-Footpaths"),
    "mackenzie": ("Mackenzie District Council",
        "https://www.mackenzie.govt.nz/services/roading-and-transport/roading-fees-and-charges"),
    "manawatu": ("Manawatū District Council",
        "https://www.mdc.govt.nz/services/fees-and-charges/roading-fees"),
    "kapiti": ("Kāpiti Coast District Council",
        "https://www.kapiticoast.govt.nz/services/fees-and-charges/transport-and-infrastructure-charges/access-and-transport-charges/"),
    "palmerston-north": ("Palmerston North City Council",
        "https://www.pncc.govt.nz/Rates-Building-Property/Building-consents-and-inspections/Building-consent/When-do-you-need-building-consent/Vehicle-crossings"),
}
CREDIT = ("This work is based on/includes Palmerston North City Council data, which is licensed for re-use "
          "under the Creative Commons Attribution 4.0 International licence.")

NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s>]))""", re.I)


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
        raise ValueError("Incomplete, changed or out-of-period vehicle crossing schedule. Fees unknown.")


def table_rows(table):
    rows = []
    hidden = r"<(?:s|strike|del|template)\b|\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden|line-through"
    require(not re.search(hidden, re.sub(r"<tr\b.*?</tr>", "", table, flags=re.S), re.I))
    for row in re.findall(r"<tr\b.*?</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        intact = len(cells) == len(re.findall(r"<t[dh]\b", row)) == len(re.findall(r"</t[dh]>", row))
        if not intact or re.search(hidden, row, re.I):
            rows.append([])
        else:
            rows.append([clean(cell) for cell in cells])
    require(rows and len(rows) == table.count("<tr") == table.count("</tr>"))
    return rows


def parse(page, council, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    require(page.count("</html>") == 1 and "\ufffd" not in page
            and not NEXT_LINK.search(page))
    year = today.year if today.month >= 7 else today.year - 1
    period = f"{year}/{str(year+1)[-2:]}"
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    require(len(tables) == page.count("<table") == page.count("</table>"))
    table, = [t for t in tables if "vehicle crossing" in clean(t).casefold()]
    header, *rows = table_rows(table)
    updated = None
    note = "GST treatment unspecified on this page."
    fees, skipped = [], []

    def add(label, basis, amount, pattern=r"\$[0-9]+(?:\.[0-9]{2})?"):
        if not re.fullmatch(pattern, amount):
            skipped.append(label)
            return
        fees.append(dict(charge=label, basis=basis, fee_nzd=amount))

    if council == "waitaki":
        require(header == ["Activity", "Basis for charge", f"{period} charges (incl GST)"])
        form = "Vehicle crossing application"
        bond = "Vehicle crossing bond"
        crossing_rows = [r for r in rows if r and "vehicle crossing" in r[0].casefold()]
        require(len(crossing_rows) <= 2 and len({r[0] for r in crossing_rows}) == len(crossing_rows))
        by_label = {r[0]: r for r in crossing_rows}
        application = by_label.get(form, [])
        if len(application) == 3 and application[1] == "Application fee":
            add(*application)
        else:
            skipped.append(form)
        deposit = by_label.get(bond, [])
        if len(deposit) == 3 and "Refundable bond" in deposit[1] and "returned if meets criteria" in deposit[1]:
            add(*deposit, pattern=r"Cost of crossing \+ [0-9]+% \+ administrative charge")
        else:
            skipped.append(bond)
        note = "GST inclusive. The bond is separate. Its administrative charge is unspecified here."
    elif council == "palmerston-north":
        terms = re.sub(r"<(s|strike|del)\b.*?</\1>", "", page, flags=re.S | re.I)
        require(header == ["Inspection type", "Fee per inspection"]
                and f"All fees include GST. Effective 1 July {year} to 30 June {year+1}." in clean(terms))
        labels = ["Inspect existing vehicle crossing", "New vehicle crossing", "Alter an existing vehicle crossing"]
        require(len(rows) <= len(labels))
        for i, expected in enumerate(labels, 1):
            code = f"T{i}"
            matches = [r for r in rows if r and r[0] == code]
            row = matches[0] if len(matches) == 1 else []
            if len(row) == 3 and row[1] == expected:
                add(f"{code} {expected}", header[1], row[2])
            else:
                skipped.append(f"{code} {expected}")
        note = "GST inclusive. Number of inspections unknown."
    elif council == "kapiti":
        require(header == ["Vehicle Crossing Permit", f"{period} Fee"])
        (basis, amount), = rows
        require("new vehicle crossing" in basis and "upgrade an existing vehicle crossing" in basis)
        add(header[0], basis, amount)
        stamp, = re.findall(r'<div class="pdate">Updated ([^<]+)</div>', page)
        updated = datetime.strptime(stamp, "%d %B %Y").date().isoformat()
    else:
        stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
        revision = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        require(revision.tzinfo is not None)
        updated = revision.astimezone(NZ).date().isoformat()
        if council == "mackenzie":
            require(header == ["Vehicle Crossing Application", f"Fees {period}"])
            (label, amount), = rows
            require(label == header[0])
            add(label, "Application", amount)
            note += " The page modification date may predate the embedded fee schedule."
        else:
            require(header == ["Fee Description", f"Fee ($) {period}"])
            (label, amount), = [r for r in rows if r and "vehicle crossing" in r[0].casefold()]
            require(label == "Vehicle Crossing consent with Corridor Access request")
            add(label, "Combined consent and request", "$" + amount)
    require(not updated or updated <= today.isoformat())
    require(fees)
    return period, fees, note, updated, skipped


def normalise(value):
    name = plain(value)
    for key, (owner, _) in SOURCES.items():
        full = plain(owner)
        district = full.removesuffix(" council")
        if name in (full, district, district.removesuffix(" city").removesuffix(" district")):
            return key
    return name.replace(" ", "-")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=normalise)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["waitaki"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        body, _, final = nzfetch.fetch_bytes(
            url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000, expect_json=False)
        expected, actual = urlsplit(url), urlsplit(final)
        if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
                or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
            raise ValueError("Redirect changed the source page")
        page = body.decode("utf-8")
        period, fees, note, updated, skipped = parse(page, args.council, datetime.now(NZ).date())
        rights = CREDIT if args.council == "palmerston-north" else f"© {owner}. Personal non-commercial use."
        if args.council == "kapiti":
            rights = f"© {owner}. See council copyright and conditions of use."
        meta = provenance(url, owner, latest_data=period, licence=rights)
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees) + len(skipped), returned=len(fees),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    page_updated=updated, paging_complete=True, conditions=note,
                    scope="Vehicle crossing fees only. Other charges may apply.")
        return result_envelope(fees, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify vehicle crossing fees: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m["latest_data"], "(NZ)")
        print(m["returned"], "of", m["total"], "fees in NZD.", m["scope"], m["conditions"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["page_updated"]:
            print("Page updated", m["page_updated"])
        for row in data["results"]:
            print(row["charge"], row["basis"], row["fee_nzd"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
