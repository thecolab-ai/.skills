#!/usr/bin/env python3
"""Read one NZ council's alcohol licence fees."""
import unicodedata
import argparse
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

NEXT_PAGE = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s/>]))""", re.I)
SOURCES = {
    "horowhenua": ("Horowhenua District Council",
        "https://www.horowhenua.govt.nz/Services/Business-Services/Alcohol-Licensing/Alcohol-Licensing-Fees-Charges"),
    "whangarei": ("Whangārei District Council",
        "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Alcohol-Licences-Certificates-Fees"),
    "palmerston-north": ("Palmerston North City Council",
        "https://www.pncc.govt.nz/Council/Fees-and-charges/Alcohol-licensing-fees-and-charges"),
}
CREDIT = ("This work is based on/includes Palmerston North City Council data, which is licensed for re-use "
          "under the Creative Commons Attribution 4.0 International licence.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete, changed or out-of-period alcohol licence schedule. Fees unknown.")


def table_rows(table):
    rows = []
    for row in re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        require(cells and len(cells) == len(re.findall(r"<t[dh]\b", row)) == len(re.findall(r"</t[dh]>", row)))
        values = [clean(cell) for cell in cells]
        if len(values) == 2 and re.search(r"<(?:del|s|strike)\b|line-through", row, re.I):
            values[1] = ""
        rows.append(values)
    require(rows and len(rows) == table.count("<tr") == table.count("</tr>"))
    return rows


def sections(page, council, year):
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    require(len(tables) == page.count("<table") == page.count("</table>") == 4)
    parts = re.split(r"<table\b.*?</table>", page, flags=re.S)
    intro = clean(parts[0])
    parsed = [table_rows(t) for t in tables]
    headers = [rows.pop(0) for rows in parsed]
    dates = f"1 July {year} to 30 June {year + 1}."
    if council == "horowhenua":
        names = ["Licence Application Fees - (New, Renewal, Variations)",
                 "License Annual Fee (payable on anniversary of license date)",
                 "Fees Payable for Other Applications", "Special Licenses"]
        require(f"All fees are GST inclusive and apply from {dates}" in intro)
        require(headers == [[name, f"{year}/{year+1} Fees (from 1 July {year})"] for name in names])
        require(parsed[-1])
        special, = parsed[-1].pop(0)
        require(all(x in special for x in ("Small Event", "Medium Event", "Large Event", "similar nature")))
        note = "GST inclusive. Council may revise charges."
    elif council == "whangarei":
        names = ["Application fee (set by bylaw)", "Annual fee (set by bylaw)",
                 "Special licence fee (set by bylaw)", "Other fees (set by regulations)"]
        require(f"{year}-{str(year+1)[-2:]} financial year" in intro
                and "GST inclusive (unless otherwise stated)" in intro
                and "Whangarei District Council Alcohol Fees Bylaw" in intro)
        summaries = ["alcohol application fee.", "alcohol annual fee.", "special license fee.", "other alcohol fees."]
        for i, name in enumerate(names):
            require(headers[i] == ["", "Amount"] and clean(parts[i]).endswith(name)
                    and summaries[i] in tables[i].split(">", 1)[0])
        footnote = clean(parts[-1].split("</p>", 1)[0])
        require(footnote.startswith("*This fee is set through the regulations"))
        note = "GST inclusive unless stated. " + footnote
        special = "Special event classes follow the council bylaw table. No event size thresholds given here."
    else:
        names = ["Licence application fee", "Licence annual fee", "Fees for other applications", "Special licences"]
        require(f"All fees include GST. Effective {dates}" in intro)
        require(headers == [["Fee category", "Fee"], ["Fee category", "Fee"],
                            ["Application type", "Fee"], ["Licence class", "Fee"]])
        for i, name in enumerate(names):
            require(name in clean(parts[i]))
        require("renew a licence, or vary the conditions" in intro and "anniversary" in clean(parts[1]))
        note = "GST inclusive. Application includes new, renewal and variation. Annual fee payable on licence anniversary."
        special = clean(parts[3]) + " " + clean(parts[4].split("</ul>", 1)[0])
        require(all(x in special for x in ("similar in nature", "Small event:", "Medium event:", "Large event:")))
    return list(zip(names, parsed)), note, special


def parse(page, council, today):
    require(page.count("</html>") == 1 and "\ufffd" not in page and not NEXT_PAGE.search(page))
    year = today.year if today.month >= 7 else today.year - 1
    groups, note, special = sections(page, council, year)
    fees, skipped = [], []
    for index, (name, rows) in enumerate(groups):
        labels = [r[0] for r in rows]
        if index < 2:
            bands = ["Very low", "Low", "Medium", "High", "Very high"]
            if council == "horowhenua":
                bands = [f"Fee Category ({b.title()})" for b in bands]
            require(labels == bands)
        elif name.startswith("Special"):
            require([label.split(":")[0] for label in labels] == ["Class 1", "Class 2", "Class 3"])
            if council != "whangarei":
                require(all("small events" in label for label in labels))
        else:
            required = ["Temporary authority", "Temporary licence", "Manager"] if council == "whangarei" else [
                "Temporary authority", "Manager", "Appeal", "Extract"]
            if council == "horowhenua":
                required.append("Application for Certificate of Compliance")
            require(all(any(label.lower().startswith(prefix.lower()) for label in labels) for prefix in required))
        require(all(labels) and len(labels) == len(set(labels)))
        for row in rows:
            require(len(row) in (1, 2))
            label = row[0]
            amount = row[1] if len(row) == 2 else ""
            if re.fullmatch(r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{2})?", amount):
                fees.append(dict(section=name, charge=label, fee_nzd=amount))
            else:
                skipped.append(f"{name} / {label}")
    require(fees)
    return f"{year}/{str(year+1)[-2:]}", fees, note, special, skipped


def normalise(value):
    name = plain(value).replace(" ", "-")
    return name


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=normalise)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["horowhenua"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000)
        period, fees, note, special, skipped = parse(page, args.council, datetime.now(NZ).date())
        rights = CREDIT if args.council == "palmerston-north" else f"© {owner}. Personal non-commercial use."
        meta = provenance(url, owner, latest_data=period, licence=rights)
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees) + len(skipped), returned=len(fees),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    special_conditions=special, paging_complete=True, conditions=note,
                    scope="Alcohol licence fees for this council only. Other charges may apply.")
        return result_envelope(fees, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify alcohol licence fees: {exc}", provenance(url, owner))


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
        print(m["special_conditions"])
        for row in data["results"]:
            print(row["section"], row["charge"], row["fee_nzd"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
