#!/usr/bin/env python3
"""Search Business Queensland invasive plant directories by common or scientific name."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

URL = ("https://www.business.qld.gov.au/industries/farms-fishing-forestry/"
       "agriculture/biosecurity/plants/invasive")
DIRECTORIES = ("prohibited", "restricted", "other")
OWNER = "Business Queensland"
NOTE = ("Directory headings only. Queensland flags changes to the Regulation. "
        "Current legal status is unknown here. See the linked schedules for the official lists.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(fragment):
    text = re.sub(r"<(?:br|li)\b[^>]*>", " ", fragment)
    return " ".join(unescape(re.sub(r"<[^>]*>", "", text)).split())


def parse(page, section, today):
    title = section.title() + " invasive plants"
    dates = re.findall(r'<meta name="page.last-updated" content="([^"]+)"', page)
    schedules = re.findall(r'href="(https://www\.legislation\.qld\.gov\.au/view/html/inforce/current/'
                           r'sl-2016-0075#sch\.1A?)"', page)
    listing = re.search(r'<nav class="species-listing"[^>]*>(.*?)</nav>', page, re.S)
    if (f">{title}</h1>" not in page or len(dates) != 1 or len(set(schedules)) != 2 or not listing
            or "</html>" not in page):
        raise ValueError(f"{section} directory changed or incomplete")
    # The publisher leaves this outer wrapper open at the end of the body.
    if "<div#page-wrapper> not closed before </body> in <body>" in empty_page.read(page).faults:
        page = page.replace("</body>", "</div></body>", 1)
    empty_page.whole_list(page)
    updated = datetime.strptime(dates[0], "%d %b %Y").date()
    if updated > today or f"Last updated: {dates[0]}" not in page:
        raise ValueError(f"Unverified {section} page date")
    cards = re.split(r'<div class="bq-qgds-card">', listing[1])[1:]
    if not cards or listing[1].count('class="species-info"') > len(cards):
        raise ValueError(f"Unrecognised {section} profile layout")
    rows, skipped = [], []
    source = URL + "/" + section
    for i, card in enumerate(cards, 1):
        links = re.findall(r'<h2>\s*<a href="([^"]+)">(.*?)</a>\s*</h2>', card, re.S)
        names = re.findall(r'<p class="scientific">(.*?)</p>', card, re.S)
        common = clean(links[0][1]) if links else ""
        scientific = clean(names[0]) if names else ""
        if (len(links) != 1 or not common or len(names) != 1 or not scientific
                or not re.fullmatch(re.escape(source) + r"/[a-zA-Z0-9_-]+", links[0][0])):
            skipped.append(dict(directory=section, position=i, name=common or scientific or None,
                                reason="Missing, ambiguous or changed profile fields"))
            continue
        rows.append(dict(common_name=common, scientific_name=scientific, profile=links[0][0],
                         directory=section, source_url=source, updated=updated.isoformat()))
    if not rows:
        raise ValueError(f"No readable {section} profiles")
    info = dict(source_url=source, updated=updated.isoformat(), total=len(cards),
                possibly_stale=today - updated > timedelta(days=365), schedules=sorted(set(schedules)))
    return rows, skipped, info


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="Part of a common or scientific name")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        term = plain(parser.parse_args(argv).query)
        if not term:
            raise Invalid("Supply a non-blank plant name")
        today = datetime.now(ZoneInfo("Australia/Brisbane")).date()
        pages, skipped, matches = {}, [], []
        for section in DIRECTORIES:
            url = URL + "/" + section
            page = nzfetch.fetch_text(url, allowed_hosts=["www.business.qld.gov.au"], timeout=12, max_bytes=1_000_000, same_page=True)
            rows, bad, pages[section] = parse(page, section, today)
            skipped.extend(bad)
            matches.extend(r for r in rows if term in plain(r["common_name"])
                           or term in plain(r["scientific_name"]))
        latest = max(p["updated"] for p in pages.values())
        warning = NOTE
        if any(p["possibly_stale"] for p in pages.values()):
            warning += " Possibly stale. At least one directory is over a year old."
        meta = dict(provenance(URL, OWNER, licence="CC BY 4.0 with exclusions", latest_data=latest),
                    attribution="© The State of Queensland " + latest[:4], directories=pages, warning=warning,
                    total=sum(p["total"] for p in pages.values()), returned=len(matches),
                    skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), paging_complete=True)
        if not matches:
            if skipped:
                return error_envelope(6, "No verified match in partial directories", meta)
            return error_envelope(2, "No matching profile. Legal status unknown.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Queensland profiles ({exc})", provenance(url, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['returned']} of {m['total']} profiles | {m['warning']}")
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], m["skipped"])
        for r in doc["results"]:
            print(r["common_name"], r["scientific_name"], r["directory"] + " directory", r["profile"], sep=" | ")
        for p in m["directories"].values():
            print(p["source_url"], "updated", p["updated"])
        print("Schedules", *m["directories"]["restricted"]["schedules"])
        print(m["attribution"], URL, "retrieved", m["retrieved_at"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
