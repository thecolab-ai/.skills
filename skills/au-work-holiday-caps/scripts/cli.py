#!/usr/bin/env python3
"""Read first Work and Holiday (subclass 462) country cap listings."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://immi.homeaffairs.gov.au/what-we-do/whm-program/status-of-country-caps"
HOST = "immi.homeaffairs.gov.au"
OWNER = "Australian Government Department of Home Affairs"
LICENCE = "CC BY 3.0 Australia for covered material"
BALLOT = "/what-we-do/whm-program/latest-news/new-work-and-holiday-subclass-462-visa-pre-application-process"
ALIASES = {"turkey": "turkiye", "czech republic": "czechia", "slovakia": "slovak republic",
           "viet nam": "vietnam"}
NOTE = ("First Work and Holiday visa (462) only. Updates can lag by up to 48 hours. "
        "Page edit date only. Current availability, remaining places and ballot status unknown.")
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s>]))""", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())



class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join("".join(cell.itertext()).split())


def country_key(label):
    return plain(label).replace("ı", "i")


def parse(page, today):
    page = visible_html(page)
    page = page.replace("\u200b", "")
    if ("</html>" not in page or "\ufffd" in page or NEXT_LINK.search(page)
            or "Work and Holiday (subclass 462)" not in page
            or "48 hours for changes to be reflected" not in page):
        raise ValueError("Incomplete or changed cap page")
    stamp, = re.findall(r'<span id="pageModified"[^>]*>(\d{1,2}/\d{1,2}/\d{4}) [^<]+</span>', page)
    edited = datetime.strptime(stamp, "%d/%m/%Y").date()
    start = today.replace(year=today.year - (today.month < 7), month=7, day=1)
    if today == start:
        raise ValueError("Program year rollover before 2 July AEST. Cap status unknown")
    if not start <= edited <= today:
        raise ValueError(f"Page edit {edited} outside current program year to date. Cap status unknown")
    body, = re.findall(r"<h2>First Work and Holiday visa application cap status</h2>\s*"
                       r"(<table\b.*?</table>)\s*<h2>Working Holiday pre-application process "
                       r"\(ballot\)</h2>", page, re.S)
    listing, = re.findall(r"<h2>Working Holiday pre-application process \(ballot\)</h2>.*?<ul>(.*?)</ul>",
                          page, re.S)
    ballot = {html.unescape(name).strip().rstrip(".") for name in
              re.findall(r"<li>([^<]+)(?:<br>)?</li>", listing)}
    if not ballot or len(ballot) != listing.count("<li"):
        raise ValueError("Missing or incomplete ballot country list")
    table = ET.fromstring(body.replace("<br>", "<br/>").replace("&nbsp;", " "))
    if ([node.tag for node in table] != ["thead", "tbody"] or len(table[0]) != 1
            or [clean(c) for c in table[0][0]] != ["Partner country", "Status of application cap", "Annual grant cap"]):
        raise ValueError("Changed application cap table headers")
    seen = set()
    rows, skipped = [], []
    linked_countries = set()
    for index, tr in enumerate(table[1], 1):
        if tr.tag != "tr" or any(c.tag != "td" or c.get("colspan", "1") != "1" or c.get("rowspan", "1") != "1" for c in tr):
            raise ValueError("Unexpected country row")
        values = [clean(c) for c in tr]
        # The final Vietnam row includes an empty layout cell.
        if len(values) == 4 and not values[-1] and not len(tr[-1]):
            values.pop()
        country = values[0] if values else ""
        key = country_key(country)
        if key and key in seen:
            raise ValueError("Duplicate country")
        seen.add(key)
        # A missing or extra cap cell does not erase the row's ballot evidence.
        label = values[1] if len(values) > 1 else ""
        linked = label.casefold() == "check ballot status"
        links = [a.get("href") for a in tr.iter("a")]
        if links != ([BALLOT] if linked else []) or (linked and not tr[1].findall(".//a")):
            raise ValueError("Unexpected ballot link")
        if linked:
            linked_countries.add(country)
        if not key or len(values) != 3:
            skipped.append(f"row {index} {country or 'unknown country'}")
            continue
        amount = values[2]
        cap = None
        if len(amount) <= 24 and re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})*|[1-9]\d*", amount):
            cap = int(amount.replace(",", ""))
        if not linked and label.casefold() not in ("open", "paused", "closed"):
            label = None
        rows.append(dict(country=country, application_cap_status=label,
                         annual_grant_cap=cap,
                         ballot_url=f"https://{HOST}{BALLOT}" if linked else None))
    if linked_countries != ballot:
        raise ValueError("Table and ballot country list disagree")
    if not any(r["annual_grant_cap"] is not None or r["application_cap_status"] for r in rows):
        raise ValueError("No readable caps or statuses")
    intro = " ".join(html.unescape(re.sub("<[^>]+>", " ", page[:page.index(body)])).split())
    notes = re.findall(
        r"Applications for countries subject to annual caps under the Work and Holiday "
        r"\(subclass 462\) program open each program year on \d{1,2} July \(Australian Eastern Standard Time\)\."
        r"|There are no caps for second or third Work and Holiday visas\.", intro)
    return edited.isoformat(), rows, skipped, notes, seen


def lookup(args):
    term = country_key(args.country or "")
    if args.country is not None and not term:
        raise InputError("Supply the full partner country name")
    body, _, final = nzfetch.fetch_bytes(
        URL, allowed_hosts={HOST}, timeout=15, max_bytes=4_000_000, expect_json=False)
    expected, actual = urlsplit(URL), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the source page")
    page = body.decode("utf-8")
    today = datetime.now(ZoneInfo("Australia/Brisbane")).date()
    edited, rows, skipped, notes, printed_keys = parse(page, today)
    if term in ALIASES and term not in printed_keys:
        term = ALIASES[term]
    matches = [r for r in rows if not term or country_key(r["country"]) == term]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=edited)
    meta.update(total_countries=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                warning=NOTE, unit="first subclass 462 visa grants per program year")
    if notes:
        meta["program_notes"] = notes
    if skipped:
        meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        message = f"Skipped {len(skipped)} country rows: " + ", ".join(skipped)
        if not matches:
            return error_envelope(6, "Incomplete table. Status unknown. " + message, meta)
    if not matches:
        return error_envelope(2, "Country absent from published table. Omit --country for labels. Status unknown.", meta)
    result = result_envelope(matches, meta)
    warnings = [f"{r['country']}: {key.replace('_', ' ')} unknown" for r in rows
                for key in ("annual_grant_cap", "application_cap_status") if r[key] is None]
    if skipped:
        warnings.append(message)
    if warnings:
        meta["partial"] = True
        result["warnings"] = warnings
    return result


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--country", help="full country label, case insensitive")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify country cap table: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | updated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total_countries']} countries on one page. {NOTE}")
        for note in meta.get("program_notes", []):
            print(note)
        for warning in data.get("warnings", []):
            print(warning)
        for row in data["results"]:
            cap = row["annual_grant_cap"]
            print(row["country"], row["application_cap_status"] or "status unknown",
                  "annual grant cap unknown" if cap is None else f"annual grant cap {cap:,} visas", sep=" | ")
            if row["ballot_url"]:
                print(row["ballot_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
