#!/usr/bin/env python3
"""Read Australian Kennards Hire store links and published local trading hours."""
import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.kennards.com.au"
ROOT = "https://" + HOST + "/"
STORES = ROOT + "branch/"
INDEX = ROOT + "sitemap.xml"
SITEMAP_NAMESPACE = "www.sitemaps.org/schemas/sitemap/0.9"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NOTE = ("Branch-local time. No schedule update date. Holiday notices may include past dates "
        "and may be incomplete. No open-now or equipment availability check.")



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


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000)
    target = final.partition("#")[0].removesuffix("/")
    if target != url.removesuffix("/"):
        if url.startswith(STORES) and target == STORES.rstrip("/"):
            # Only the verified directory fallback can establish a missing slug.
            branch_record(raw.decode("utf-8-sig"))
        raise ValueError("Redirect changed the requested resource")
    return raw.decode("utf-8-sig")


def branch_links(xml, skipped):
    root = ET.fromstring(xml)
    ns, _, name = root.tag.partition("}")
    require(ns.removeprefix("{http://") == SITEMAP_NAMESPACE and name == "urlset" and len(root),
            "Expected Kennards sitemap")
    ns += "}"
    seen = set()
    for pos, entry in enumerate(root, 1):
        url = entry.findtext(ns + "loc")
        if (entry.tag != ns + "url" or len(entry.findall(ns + "loc")) != 1
                or not url or not url.startswith(ROOT)):
            skipped.append(f"Sitemap entry {pos}")
            continue
        if url.startswith(STORES):
            slug = url.removeprefix(STORES)
            if not re.fullmatch(r"[a-z0-9-]+", slug) or slug in seen:
                skipped.append(slug.split("?")[0] or f"Sitemap entry {pos}")
                continue
            seen.add(slug)
            yield dict(slug=slug, url=url)


def search(query):
    query = plain(query).replace(".", "").replace("&", " and ")
    needle = "-".join(query.split())
    if not re.fullmatch("[a-z0-9][a-z0-9-]*", needle):
        raise InputError("Use words or part of a store slug")
    skipped = []
    stores = list(branch_links(fetch(INDEX), skipped))
    require(stores, "Empty branch directory")
    words = set(needle.split("-"))
    rows = [r for r in stores if needle in r["slug"] or words.issubset(r["slug"].split("-"))]
    if not rows:
        require(not skipped, "Cannot verify a match in the partial sitemap")
        raise InputError("No matching branch links. Try part of a name")
    return rows, dict(branch_links=len(stores), latest_data=None,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                      note="Undated sitemap URL matches only. May include specialist or non-retail locations.")


def branch_record(page):
    require("</html>" in page and "\ufffd" not in page, "Incomplete branch page")
    payload, = re.findall(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
    site = json.loads(payload)["props"]["pageProps"]["layoutData"]["sitecore"]
    params = site["context"]["routeParams"]
    if params == {} and site["route"]["name"] == "branch" and re.search(r"<h1\b[^>]*>Find a Branch</h1>", page):
        raise InputError("Branch link not found. Try search")
    return params["branchValue"]


class VisibleText(HTMLParser):
    """Keep the text used to verify branch data out of hidden or withdrawn blocks."""
    excluded = {"script", "style", "template", "del", "s", "strike", "head"}
    void = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.parts = []
        self.ignored = []

    def handle_starttag(self, tag, attrs):
        if tag in self.void:
            return
        attrs = dict(attrs)
        if (self.ignored or tag in self.excluded or "hidden" in attrs
                or attrs.get("aria-hidden") == "true"
                or re.search(r"display\s*:\s*none|visibility\s*:\s*(hidden|collapse)|line-through",
                             attrs.get("style") or "", re.I)):
            self.ignored.append(tag)

    def handle_endtag(self, tag):
        if self.ignored and self.ignored[-1] == tag:
            self.ignored.pop()

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def details(page, slug, skipped):
    branch = branch_record(page)
    require(branch["slug"] == slug and branch["url"] == "/branch/" + slug
            and isinstance(branch["name"], str) and branch["name"].strip(), "Wrong branch")
    addr = branch["address"]
    require(addr["country"] == "AU", "Unexpected country")
    fields = ("streetLine1", "streetLine2", "suburb", "state", "postcode")
    if all(addr[key] is None or not addr[key].strip() for key in fields):
        address = None
    else:
        require(addr["state"] in ("ACT", "NSW", "VIC", "QLD", "SA", "TAS", "WA", "NT")
                and re.fullmatch("[0-9]{4}", addr["postcode"]), "Unrecognised address")
        require(all(isinstance(addr[k], str) and addr[k].strip() for k in ("streetLine1", "suburb")),
                "Missing street or suburb")
        street = ", ".join(filter(None, (addr["streetLine1"], addr["streetLine2"])))
        address = f"{street}, {addr['suburb']} {addr['state']} {addr['postcode']}"
    visible = VisibleText()
    visible.feed(page)
    visible.close()
    text = " ".join(" ".join(visible.parts).split())
    phone = branch.get("phone")
    if not (isinstance(phone, str) and re.fullmatch(r"[+()0-9 -]{6,25}", phone)
            and f"Phone {phone} " in text):
        phone = None
    regular, notices = {}, {}
    clock = r"(?:0?[1-9]|1[0-2]):[0-5][0-9][AP]M"
    for row in branch["workingHours"]:
        label, stamp = row["title"], row["date"]
        opening, closing = row.get("openingTime"), row.get("closingTime")
        if stamp in ("", "00010101T000000Z"):
            require(label in DAYS and label not in regular, "Unexpected or duplicate weekday")
            if opening == closing == "":
                hours = "Closed"
            elif all(isinstance(t, str) and re.fullmatch(clock, t) for t in (opening, closing)):
                hours = f"{opening} - {closing}"
            else:
                hours = None
            if not hours or f"{label} {hours}" not in text:
                skipped.append(label)
                hours = None
            regular[label] = hours
        else:
            require(re.fullmatch(r"[0-9]{8}T000000", stamp) and opening == closing == ""
                    and label.strip() and label not in DAYS, "Unrecognised holiday")
            day = datetime.strptime(stamp[:8], "%Y%m%d").date()
            require(day not in notices and f"{label} ({day:%d %B %Y})" in text, "Unconfirmed holiday hours")
            notices[day] = label
    require(len(regular) == 7 and bool(notices) == ("Public Holiday Trading Hours" in text),
            "Missing trading hours")
    require(not skipped or any(h and h != "Closed" for h in regular.values()),
            "Cannot verify the trading time format")
    if notices:
        printed = re.findall(r"\(([0-9]{2} [A-Za-z]+ [0-9]{4})\)", text.split("Public Holiday Trading Hours", 1)[1])
        require(len(printed) == len(notices), "Unmatched holiday dates")
    return dict(name=branch["name"], address=address, phone=phone, weekly={day: regular[day] for day in DAYS},
                holiday_notices=[dict(date=d.isoformat(), notice=notices[d]) for d in sorted(notices)] or None)


def render(doc):
    meta = doc["meta"]
    print(f"Kennards Hire • {meta['retrieved_at']} • {meta['source_url']}")
    print(f"{meta['total']} returned • {meta['note']}")
    if meta.get("skipped_count"):
        print("Partial. Skipped", meta["skipped_count"], "•", ", ".join(meta["skipped"]))
    for row in doc["results"]:
        if "slug" in row:
            print(row["slug"], row["url"])
            continue
        print(row["name"], "•", row["address"] or "Address unknown")
        if row["phone"]:
            print("Phone", row["phone"])
        for day, hours in row["weekly"].items():
            print(day, hours or "Unknown")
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

    def metadata():
        return provenance(url, "Kennards Hire", licence="Personal use or informing others. See Kennards disclaimers.")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            rows, info = search(args.value)
        else:
            if not re.fullmatch("[a-z0-9][a-z0-9-]{0,180}", args.value):
                raise InputError("Use an exact branch slug from search")
            url = STORES + args.value
            skipped = []
            rows = [details(fetch(url), args.value, skipped)]
            missing = rows[0]["address"] is None
            note = NOTE + (" Address not published. Retail access unknown." if missing else "")
            info = dict(note=note, latest_data=None, timezone="branch local", partial=missing or bool(skipped),
                        skipped_count=len(skipped), skipped=skipped)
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
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        render(doc)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
