#!/usr/bin/env python3
"""Read one NZ council's published dog registration fee schedule."""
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
import empty_page
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "upper-hutt": ("Upper Hutt City Council", "https://www.upperhutt.govt.nz/council/fees-and-charges/Animal-management"),
    "whangarei": ("Whangārei District Council",
                  "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Animal-Fees"),
    "horowhenua": ("Horowhenua District Council",
                   "https://www.horowhenua.govt.nz/Services/Home-Property/Dogs-Animals/Dog-Renewal-Registration"),
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete or changed dog registration fee schedule. Charges unknown.")


def rows(table):
    result = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        require(len(cells) == len(re.findall(r"<t[dh]\b", row)))
        result.append([text(c) for c in cells])
    require(result and len(result) == table.count("<tr"))
    return result


def parse(page, council, today):
    title = {"upper-hutt": "Animal management fees and charges", "whangarei": "Animals fees and charges",
             "horowhenua": "Dog Renewal Registration"}[council]
    match = re.search(r"<h1\b[^>]*oc-page-title[^>]*>(.*?)</h1>", page, re.S)
    require(match and text(match[1]) == title and page.count("</html>") == 1
            and not re.search(r"""rel\s*=\s*["']?next\b""", page, re.I))
    empty_page.no_next_page(page)
    body = page[match.end():]
    tables = list(re.finditer(r"<table\b[^>]*>(.*?)</table>", body, re.S))
    require(tables and len(tables) == body.count("<table") == body.count("</table>"))
    index = 1 if council == "horowhenua" else 0
    require(not any(re.search(r"Dog registration \d|Dog class|Dog Registration \d", text(t[1]))
                    for i, t in enumerate(tables) if i != index))
    intro = text(body[:tables[index].start()])
    header, *data = rows(tables[index][1])
    published = re.search(r"\b20[0-9]{2}\b", " ".join(header))
    require(published)
    year = int(published[0])
    end = year + 1
    require(len(set(row[0] for row in data)) == len(data) and all(row[0] for row in data))
    fees = []
    if council == "upper-hutt":
        require(f"GST inclusive and are effective from 1 July {year}." in intro
                and "the actual costs will be charged" in intro
                and "fee rates are calculated proportionally for the year" in intro
                and f"status cannot be claimed if paying after 31 July {year}" in intro
                and "Fee classes SO and SN will change to J or N" in intro)
        require(header == [f"Dog registration {year}– {end}", "CLASS",
                           f"FEE IF PAID BY 31 JULY {year}", f"FEE IF PAID AFTER 31 JULY {year}"]
                and [r[1] for r in data] == "GD PD RD SO SN J N K".split())
        notes = ["GST inclusive. Higher actual costs are charged. Proportional fees from three months of age.",
                 f"Responsible owner status cannot be claimed after 31 July {year}. SO and SN change to J or N. "
                 "The amounts below are as printed. Applicable class for a particular dog unknown."]
        for label, code, early, late in data:
            fees.append(dict(dog_class=label, code=code, early=early, late=late))
    elif council == "whangarei":
        require(f"{year}-{str(end)[-2:]} financial year" in intro and "GST inclusive (unless otherwise stated)" in intro
                and header == ["Dog class", "Explanation of dog class",
                               f"Discount fee (‘early bird’) if paid on or before 31 July {year}",
                               f"Fee for registration on or after 1 August {year}"])
        require(len(data) == 6 and [r[0] for r in data] == ["Pet (P)", "Desexed pet (DP)", "Working dog (W)",
                "Disability assist dog (D)", "Dangerous dog", "Puppy"])
        notes = ["GST inclusive unless otherwise stated."]
        for label, explanation, early, late in data[:-1]:
            fees.append(dict(dog_class=label, explanation=explanation or None, early=early, late=late))
        require(len(data[-1]) == 3 and data[-1][2].startswith("Pro rata") and 'colspan="2"' in tables[0][1])
        fees.append(dict(dog_class="Puppy", condition=data[-1][2]))
    else:
        card = re.search(r"From \d+ \w+ \d{4}, a [\d.]+% convenience fee applies to credit or debit card payments\.", intro)
        require(card and f"GST inclusive and apply from 1 July {year} to 30 June {end}" in intro
                and f"due on or before 31 July {year}" in intro
                and header == ["Dog Registration", f"{year}/{end} Fees (from 1 July {year})"]
                and len(data) == 13 and data[-1][0] == "Late Fee" and len(data[-1]) == 2)
        penalty = re.fullmatch(r"Fee plus (\d+%) if paid after 31 July", data[-1][1])
        require(penalty and f"after 31 July will incur a {penalty[1]} late fee" in intro)
        notes = ["GST inclusive.", card[0], f"Due by 31 July {year}. {data[-1][1]}."]
        for label, fee in data[:-1]:
            fees.append(dict(dog_class=label, fee=fee))
    missing = []
    free = {"upper-hutt": "no charge", "whangarei": "No fee", "horowhenua": "Free"}[council]
    amounts = 0
    for row in fees:
        label = row["dog_class"]
        if "explanation" in row and not row["explanation"] and label != "Dangerous dog":
            missing.append(f"{label} explanation")
        for key in ("early", "late", "fee"):
            if key not in row or row[key] == free:
                continue
            if re.fullmatch(r"\$[0-9]+\.[0-9]{2}", row[key]):
                amounts += 1
            else:
                row[key] = None
                missing.append(f"{label} {key} fee" if key != "fee" else f"{label} fee")
    require(amounts)
    if missing:
        notes.append(f"Unknown fields ({len(missing)}): {', '.join(missing)}. Check with the council.")
    current = today.year - (today.month < 7)
    if year != current:
        period = "has ended" if year < current else "has not started"
        notes.append(f"Published fee year {year}/{end} {period}, current fees unknown.")
    return f"{year}/{end}", fees, notes, bool(missing), header[-2:] if council != "horowhenua" else header[-1:]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=lambda s: plain(s).replace(" ", "-"))
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["upper-hutt"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1_500_000, same_page=True)
        latest, fees, notes, partial, headings = parse(page, args.council, datetime.now(NZ).date())
        meta = provenance(url, owner, latest_data=latest, licence=f"© {owner}. Personal non-commercial use.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees), paging_complete=True,
                    fee_headings=headings, partial=partial,
                    conditions=notes)
        return result_envelope(fees, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Missing, changed or inconsistent dog registration fees. Charges unknown.", provenance(url, owner))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['licence']} Dog registration {meta['latest_data']} · Pacific/Auckland")
        print(f"{meta['total']} classes · full registration table · NZD")
        for note in meta["conditions"]:
            print(note)
        print("Dog class | " + " | ".join(meta["fee_headings"]))
        for row in data["results"]:
            label = " — ".join(row[k] for k in ("dog_class", "code", "explanation") if row.get(k))
            print(label + " | " + " | ".join(row[k] or "unknown" for k in ("fee", "early", "late", "condition") if k in row))
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
