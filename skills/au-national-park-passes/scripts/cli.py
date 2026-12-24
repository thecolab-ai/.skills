#!/usr/bin/env python3
"""Read one Parks Australia entry pass fee schedule."""
import argparse
from datetime import datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Parks Australia"
RIGHTS = "© Parks Australia (Commonwealth of Australia). No open licence identified."
URLS = {"uluru": "https://uluru.gov.au/plan/buy-your-pass/",
        "kakadu": "https://kakadu.gov.au/plan/passes/",
        "booderee": "https://booderee.gov.au/plan/park-passes-permits/"}
VERIFIED = {"uluru": "2024-12-04", "kakadu": "2026-10-27", "booderee": "2024-12-04"}
NOTE = ("Published table only. Page modification is not a fee effective date. "
        "Current charges and eligibility unknown. Separate notices may have expired.")
PRICE = r"\$\d+(?:\.\d{2})?"
SEASONS = ["Dry Season (15 May - 31 October)", "Tropical Summer (1 November - 14 May)"]
PASSES = ["1 Day Pass", "1 Day Pass (concession)", "1 Year Pass", "2 Year Pass"]


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split()).replace(" .", ".")


def matrix(table, park):
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if (len(rows) != table.count("<tr") or len(rows) != table.count("</tr>")
            or re.search("rowspan|colspan", table[table.index("<tbody>"):]) and park != "uluru"):
        raise ValueError("Changed table structure")
    result = []
    for row in rows:
        cells = [clean(body) for body in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)]
        if len(cells) != len(re.findall(r"<t[dh]\b", row)) or " ".join(filter(None, cells)) != clean(row):
            raise ValueError("Changed fee cells")
        result.append(cells)
    if not result or " ".join(clean(row) for row in rows) != clean(table):
        raise ValueError("Missing or unexpected table notes")
    return result


def offer(label, period, fee, pattern=PRICE + " per pass"):
    return dict(applies_to=label, period=period, charge=fee if re.fullmatch(pattern, fee) else None)


def fees(table, park):
    header, *rows = matrix(table, park)
    if park == "booderee":
        (vehicle, *prices), = rows
        if header != ["", *PASSES] or vehicle != "VEHICLE (INCLUDING MOTORCYCLE)":
            raise ValueError("Changed vehicle pass headings")
        return [offer(vehicle, period, price) for period, price in zip(PASSES, prices, strict=True)]
    if park == "kakadu":
        if header != ["For each:", *SEASONS] or [row[0] for row in rows] != [
                "Adult (16 years and over)", "Child (aged 5-15 years)",
                "Family (2 adults and 2 or more children)", "Concession*"]:
            raise ValueError("Changed seasonal pass categories")
        return [offer(label, season, price) for label, *prices in rows
                for season, price in zip(SEASONS, prices, strict=True)]
    (adult, short), (annual,), (vehicle, resident), (operator, discount) = rows
    if (header != ["For each:", ""] or table.count("rowspan") != 1
            or '<td rowspan="2">Adult' not in table or adult != "Adult (18 years and over)"
            or not all(x in vehicle for x in ("resident of the Northern Territory", "driver and all passengers",
                                               "excludes tour or hire vehicles", "registered in the Northern Territory"))
            or "Commercial tour operators and approved sales agents adult park use fees purchased online" != operator):
        raise ValueError("Changed adult, vehicle or operator schedule")
    return [offer(adult, "3 days", short, PRICE + " for 3 days"),
            offer(adult, "annual pass", annual, PRICE + " annual pass"),
            offer(vehicle, "annual pass", resident, PRICE + " per annual pass"),
            offer(operator, None, discount, r"\d+(?:\.\d+)?% discount on total fees payable")]


def conditions(park, main):
    paragraphs = [clean(x) for x in re.findall(r"<p\b[^>]*>(.*?)</p>", main, re.S)]

    def one(*markers):
        text, = [p for p in paragraphs if all(x in p for x in markers)]
        return text

    notices = []
    if park == "kakadu":
        rules = [one("free for Northern Territory residents"), one("Park passes are valid for 7 days"),
                 one("*valid for a recipient", "disability pension", "carer", "Seniors Card", "veteran"),
                 one("Kakadu National Park only", "separate"), one("school groups", "exemption from park fees")]
        before = main.split("<table>")[0]
        if "$" in before or "wet season rates" in before:
            notice = one("park passes purchased to visit", "wet season rates")
            items = [clean(x) for x in re.findall("<li>(.*?)</li>", before, re.S)]
            if (not re.search(r"between \d+ \w+ to \d+ \w+ \d{4}", notice)
                    or len(items) != 4 or any(not re.fullmatch(key + ": " + PRICE + r" \(usually " + PRICE + r"\)", item)
                    for key, item in zip(("Adult", "Children", "Family", "Concession"), items))):
                raise ValueError("Changed special price notice")
            notices.append(" ".join([notice, *items]))
    elif park == "uluru":
        rules = [one("under 18 years go free"),
                 one("National Park only", "separate", "Kakadu"), one("school students", "eligible for free entry"),
                 one("additional permit", "commercial activities")]
    else:
        rules = [one("do not need to buy a park pass", "on foot or by bicycle"), one("arriving in the park by boat", "pre-purchase"),
                 one("passing through Booderee waters", "do not have to buy a pass"),
                 one("Fees apply to camp")]
        notices = [p for p in paragraphs if "entry station" in p and "closed" in p]
    return rules, notices


def parse(page, park, now):
    if (f'rel="canonical" href="{URLS[park]}"' not in page or "</html>" not in page
            or "\ufffd" in page or re.search(r">\s*Load more", page, re.I)):
        raise ValueError("Wrong, incomplete or paged pass information")
    empty_page.no_next_page(page)
    stamp, = re.findall(r'"dateModified":"([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not modified.tzinfo or modified > now or modified.date().isoformat() < VERIFIED[park]:
        raise ValueError("Future or older than verified edition")
    main, = re.findall(r'<main id="content">(.*?)</main>', page, re.S)
    table, = re.findall(r"<table>(.*?)</table>", main, re.S)
    if main.count("<table") != 1 or "</tbody>" not in table:
        raise ValueError("Changed pass tables")
    rules, notices = conditions(park, main)
    return fees(table, park), stamp, rules, notices


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("park", choices=URLS)
    parser.add_argument("--json", action="store_true")
    url = URLS["kakadu"]
    try:
        park = parser.parse_args(argv).park
        url = URLS[park]
        page = nzfetch.fetch_text(url, allowed_hosts={park + ".gov.au"}, timeout=15, max_bytes=2000000, same_page=True)
        rows, stamp, rules, notices = parse(page, park, datetime.now(timezone.utc))
        readable = [r for r in rows if r["charge"] is not None]
        skipped = [r["applies_to"] + " / " + (r["period"] or "discount") for r in rows if r["charge"] is None]
        if not readable:
            raise ValueError("No verifiable pass charges")
        meta = provenance(url, OWNER, licence=RIGHTS, latest_data=stamp)
        meta.update(park=park, total=len(rows), returned=len(readable), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    timezone="Australia/Sydney" if park == "booderee" else "Australia/Darwin",
                    currency="AUD", conditions=rules, notices=notices, note=NOTE)
        return result_envelope(readable, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Pass information unavailable. {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Cannot verify park pass schedule. {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"], RIGHTS)
        print(m["returned"], "of", m["total"], "entries AUD", m["timezone"], "page modified", m["latest_data"], NOTE)
        if m["partial"]:
            print("Partial, skipped", m["skipped_count"], *m["skipped"], sep=" | ")
        for notice in m["notices"]:
            print("Separate notice", notice, sep=" | ")
        for row in data["results"]:
            print(" | ".join(filter(None, (row["applies_to"], row["period"], row["charge"]))))
        print(*m["conditions"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
