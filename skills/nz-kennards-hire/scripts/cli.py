#!/usr/bin/env python3
"""Read New Zealand Kennards Hire store links and published local trading hours."""
import argparse
import unicodedata
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.kennardshire.co.nz"
ROOT = "https://" + HOST + "/"
STORES = ROOT + "branch/"
INDEX = ROOT + "sitemap.xml"
SITEMAP_NAMESPACE = "www.sitemaps.org/schemas/sitemap/0.9"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NOTE = ("Pacific/Auckland time. No schedule update date. Holiday notices may include past dates "
        "and may be incomplete. No open-now or equipment availability check.")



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


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000, same_page=True)


def sitemap(xml, tag, child):
    require("<!DOCTYPE" not in xml and "<!ENTITY" not in xml, "Unexpected XML declarations")
    root = ET.fromstring(xml)
    ns, _, name = root.tag.partition("}")
    require(ns.removeprefix("{http://") == SITEMAP_NAMESPACE and name == tag and len(root),
            "Expected Kennards sitemap")
    ns += "}"
    for entry in root:
        require(entry.tag == ns + child and len(entry.findall(ns + "loc")) == 1, "Changed sitemap entry")
        url = entry.findtext(ns + "loc")
        require(url and url.startswith(ROOT), "Unknown sitemap host")
        yield url, entry.findtext(ns + "lastmod")


def search(query):
    needle = "-".join(plain(query).split())
    if not re.fullmatch("[a-z0-9][a-z0-9-]*", needle):
        raise InputError("Use words or part of a store slug")
    stores = {}
    skipped = []
    for url, _ in sitemap(fetch(INDEX), "urlset", "url"):
        if not url.startswith(STORES):
            continue
        slug = url.removeprefix(STORES)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,180}", slug) or slug in stores:
            skipped.append(url.partition("?")[0].partition("#")[0])
            continue
        stores[slug] = dict(slug=slug, url=url)
    require(stores, "Empty branch directory")
    rows = [r for slug, r in stores.items() if needle in slug]
    note = "Undated sitemap URL matches only. May include specialist or non-retail locations."
    if skipped:
        note += f" Partial search. Invalid or duplicate links skipped {len(skipped)}."
    return rows, dict(branch_links=len(stores) + len(skipped), latest_data=None, note=note,
                      partial=bool(skipped), skipped_count=len(skipped), skipped_links=skipped)


def details(page, slug):
    require("</html>" in page and "\ufffd" not in page, "Incomplete branch page")
    payload, = re.findall(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
    params = empty_page.no_error(json.loads(payload))["props"]["pageProps"]["layoutData"]["sitecore"]["context"]["routeParams"]
    # Unknown slugs can serve the branch finder with HTTP 200.
    if params == {} and "<title>Find a Branch" in page:
        raise InputError("Branch link not found. Try search")
    require(isinstance(params, dict) and "branchValue" in params, "Missing branch details")
    branch = params["branchValue"]
    require(branch["slug"] == slug and branch["url"] == "/branch/" + slug
            and isinstance(branch["name"], str) and branch["name"].strip(), "Wrong branch")
    addr = branch["address"]
    require(addr["country"] == "NZ" and isinstance(addr["state"], str) and addr["state"].strip()
            and re.fullmatch("[0-9]{4}", addr["postcode"]), "Unrecognised address")
    require(all(isinstance(addr[k], str) and addr[k].strip() for k in ("streetLine1", "suburb")),
            "Missing street or suburb")
    street = ", ".join(filter(None, (addr["streetLine1"], addr["streetLine2"])))
    address = f"{street}, {addr['suburb']} {addr['state']} {addr['postcode']}"
    visible = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", visible)).split())
    phone = branch["phone"].strip()
    require(phone and phone in text and addr["postcode"] in text, "Unconfirmed phone or postcode")
    require(all(type(branch[k]) is bool for k in ("isSpecialist", "isGeneralHire")), "Unverified branch type")
    regular, notices = {}, {}
    clock = r"(?:0?[1-9]|1[0-2]):[0-5][0-9][AP]M"
    for row in branch["workingHours"]:
        label, stamp = row["title"], row["date"]
        opening, closing = row["openingTime"], row["closingTime"]
        if stamp in ("", "00010101T000000Z"):
            require(label in DAYS and label not in regular, "Unexpected or duplicate weekday")
            if opening == closing == "":
                hours = "Closed"
            else:
                require(re.fullmatch(clock, opening) and re.fullmatch(clock, closing), "Changed time")
                hours = f"{opening} - {closing}"
            require(f"{label} {hours}" in text, "Unconfirmed daily trading hours")
            regular[label] = hours
        else:
            require(re.fullmatch(r"[0-9]{8}T000000", stamp) and opening == closing == ""
                    and label.strip() and label not in DAYS, "Unrecognised holiday")
            day = datetime.strptime(stamp[:8], "%Y%m%d").date()
            require(day not in notices and f"{label} ({day:%d %B %Y})" in text, "Unconfirmed holiday hours")
            notices[day] = label
    require(len(regular) == 7 and bool(notices) == ("Public Holiday Trading Hours" in text),
            "Missing trading hours")
    if notices:
        printed = re.findall(r"\(([0-9]{2} [A-Za-z]+ [0-9]{4})\)", text.split("Public Holiday Trading Hours", 1)[1])
        require(len(printed) == len(notices), "Unmatched holiday dates")
    return dict(name=branch["name"], address=address, phone=phone,
                general_hire=branch["isGeneralHire"], specialist=branch["isSpecialist"],
                weekly={day: regular[day] for day in DAYS},
                holiday_notices=[dict(date=d.isoformat(), notice=notices[d]) for d in sorted(notices)] or None)


def render(doc):
    meta = doc["meta"]
    print(f"Kennards Hire • {meta['retrieved_at']} • {meta['source_url']}")
    print(f"{meta['total']} returned • {meta['note']}")
    if "branch_links" in meta:
        print("Branch links checked", meta["branch_links"])
        for url in meta["skipped_links"]:
            print("Skipped", url)
    for row in doc["results"]:
        if "slug" in row:
            print(row["slug"], row["url"])
            continue
        print(row["name"], "•", row["address"], "•", row["phone"])
        print("General hire", row["general_hire"], "• Specialist", row["specialist"])
        for day, hours in row["weekly"].items():
            print(day, hours)
        print("Holiday notices:", len(row["holiday_notices"]) if row["holiday_notices"] else "unknown")
        for item in row["holiday_notices"] or []:
            print(item["date"], item["notice"])


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "hours"])
    parser.add_argument("value", help="Name fragment for search, exact branch slug for hours")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    retry = None
    info = {}

    def metadata():
        return provenance(url, "Kennards Hire", licence="Personal use or informing others. See Kennards disclaimers.")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            rows, info = search(args.value)
            if not rows and info["partial"]:
                raise ValueError("Cannot rule out a match. " + info["note"])
            if not rows:
                raise InputError("No matching branch links. Try part of a name. " + info["note"])
        else:
            if not re.fullmatch("[a-z0-9][a-z0-9-]{0,180}", args.value):
                raise InputError("Use an exact branch slug from search")
            url = STORES + args.value
            rows = [details(fetch(url), args.value)]
            info = dict(note=NOTE, latest_data=None, timezone="Pacific/Auckland")
        doc = result_envelope(rows, dict(metadata(), **info, total=len(rows), paging_complete=True))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited and url.startswith(STORES):
            code, message = 2, "Branch link not found. Try search"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Branch page unavailable: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, ET.ParseError) as exc:
        code, message = 6, f"Unexpected Kennards response: {exc}"
    if code:
        doc = error_envelope(code, message, dict(metadata(), **info), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        render(doc)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
