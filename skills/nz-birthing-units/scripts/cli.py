#!/usr/bin/env python3
"""Read regional birthing unit listings from Find Your Midwife."""
import argparse
import unicodedata
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.findyourmidwife.co.nz"
BASE = "https://www.findyourmidwife.co.nz"
URL = BASE + "/birthing-units/search"
OWNER = "New Zealand College of Midwives"
LICENCE = "© New Zealand College of Midwives and site creators. See https://www.findyourmidwife.co.nz/terms"
NOTE = ("Undated directory, possibly outdated. Categories as listed. Availability, current services "
        "and whether a facility is operating are unknown.")


class Invalid(Exception):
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


def fold(text):
    return "".join(c for c in plain(text) if c.isalnum())


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=3000000, same_page=True)
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete HTML")
    empty_page.whole_list(page)
    return page


def regions(page):
    # The region selector embeds its options in the server-rendered page.
    source = page.replace(r'\"', '"')
    options = re.findall(r'"data":(\[\{"Id":\d+,"Name":"[^\]]+\}\]),"submitOnSelect":true', source)
    if len(options) != 1 or "Find a birthing unit in your region" not in page:
        raise ValueError("Cannot verify region selector")
    rows, seen = [], set()
    for entry in empty_page.no_error(json.loads(options[0])):
        name, code = entry["Name"].strip(), entry["Id"]
        if not fold(name) or type(code) is not int or code <= 0 or fold(name) in seen or code in seen:
            raise ValueError("Invalid or duplicate region")
        seen.update((fold(name), code))
        rows.append(dict(region=name, url=f"{URL}/{code}"))
    return rows


def parse(page, region):
    names = re.findall(r"<h1[^>]*>Community birthing units and hospitals in ([^<]+)</h1>", page)
    if len(names) != 1 or html.unescape(names[0]) != region:
        raise ValueError("Wrong region")
    counts = re.findall(r'<p[^>]*>(\d+)<!-- --> <!-- --> Search Results</p>', page)
    if len(counts) != 1:
        raise ValueError("Missing or empty result count")
    section = page.split("<!-- --> Search Results</p>")[1].split("<section", 1)[1]
    section, closed, _ = section.partition("</section>")
    groups = re.split(r'<h2[^>]*>([^<]+)</h2>', section)
    if not closed or section.count("<h2") != section.count('class="mb-14 grid ') or len(groups) != 1 + section.count("<h2") * 2:
        raise ValueError("Unrecognised category headings")
    rows, seen = [], set()
    for label, block in zip(groups[1::2], groups[2::2]):
        cards = re.findall(r'<a [^>]*href="(/birthing-units/[a-zA-Z0-9_-]+)"[^>]*>(.*?)</a>', block, re.S)
        if label not in ("Birthing Units", "Hospitals") or label in seen:
            raise ValueError("Unknown or empty facility group")
        seen.add(label)
        for link, body in cards:
            fields = re.findall(r'<div class="text-base font-medium">([^<]+)</div><p class="text-sm">([^<]+)</p>', body)
            if len(fields) != 1 or link in seen or link == "/birthing-units/search":
                raise ValueError("Changed or repeated facility")
            name, area = (html.unescape(v).strip() for v in fields[0])
            if not name or not area:
                raise ValueError("Missing facility name or area")
            seen.add(link)
            rows.append(dict(name=name, category=label, area=area, url=BASE + link))
    if len(rows) != int(counts[0]) or len(rows) != section.count("<a "):
        raise ValueError("Incomplete facility list")
    if not rows:
        empty_page.check(page, region="main", notice="0 Search Results",
                         heading=f"Community birthing units and hospitals in {region}")
    return rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", help="full region name, omit to list regions")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        rows = regions(fetch(url))
        region = None
        if args.region is not None:
            match = next((r for r in rows if fold(r["region"]) == fold(args.region)), None)
            if not match:
                raise Invalid("Unknown region. Omit --region to list published names.")
            url, region = match["url"], match["region"]
            rows = parse(fetch(url), region)
        meta = provenance(url, OWNER, latest_data=None, licence=LICENCE)
        meta.update(region=region, total=len(rows), returned=len(rows), paging_complete=True,
                    next_page=None, notice=NOTE)
        if not rows:
            meta["notice"] += " No facilities listed. Current maternity service availability is unknown."
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify birthing directory ({exc}). Check the source.", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["region"] or "Regions", "|", meta["total"], "listings, all returned")
        print(meta["notice"])
        for row in data["results"]:
            if meta["region"]:
                print(row["category"], row["name"], row["area"], row["url"], sep=" | ")
            else:
                print(row["region"], row["url"], sep=" | ")
        print(meta["licence"], meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
