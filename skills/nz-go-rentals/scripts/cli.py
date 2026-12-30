#!/usr/bin/env python3
"""Read office and vehicle service windows for one GO Rentals NZ branch."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "GO Rentals"
HOST = "www.gorentals.co.nz"
BASE = "https://" + HOST + "/rental-car-locations/"
INDEX = "https://" + HOST + "/sitemap.xml"
BRANCHES = ("auckland-airport", "auckland-city", "waiheke", "wellington", "nelson",
            "greymouth", "christchurch", "queenstown", "dunedin", "invercargill-airport")
CLOCK = r"(?:[01]\d|2[0-3]):[0-5]\d"
WINDOW = rf"{CLOCK} - {CLOCK}"
OFFICE = WINDOW + r", 7 days a week\."
NOTICE = ("Regular hours in Pacific/Auckland. Holiday exceptions, effective dates, fees, "
          "live service and availability unknown. Vehicle service windows do not guarantee staffed pickup.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def branch_slug(value):
    name = plain(value).replace(" ", "-")
    if name in ("wellington-airport", "christchurch-airport", "queenstown-airport",
                "nelson-airport", "dunedin-airport"):
        return name.removesuffix("-airport")
    return {"invercargill": "invercargill-airport", "waiheke-island": "waiheke",
            "greymouth-train-station": "greymouth", "greymouth-railway-station": "greymouth"}.get(name, name)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def require(ok):
    if not ok:
        raise ValueError("Missing or changed branch details")


def text(raw):
    require(not re.search(r"<(?:s|strike|del)\b|\shidden\b|line-through|display\s*:\s*none|"
                          r"visibility\s*:\s*hidden", raw, re.I))
    value = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())
    require(value and "\ufffd" not in value)
    return value


def one(pattern, value):
    match, = re.findall(pattern, value, re.S)
    return match


def after_hours(branch, page, vehicle):
    if branch == "greymouth":
        require(vehicle == "Office hours only. After-hours by arrangement.")
        return [vehicle]
    sections = re.findall(r"<summary\b[^>]*>(.*?)</summary>(.*?)</details>", page, re.S)

    def answer(title):
        body, = [b for h, b in sections if re.search(title, re.sub("<[^>]+>", "", h), re.I)]
        return text(body)

    pickup = answer("after-hours pick-up$")
    drop = answer(r"^\s*After[ -]hours (?:drop-off|returns)")
    if branch == "auckland-city":
        require(vehicle == "Office hours only.")
        return [one(r"We don’t offer after-hours pick-ups [^.]+\.", pickup),
                one(r"We don’t have an after-hours key drop [^.]+\.", drop)]
    if branch == "wellington":
        require(vehicle.startswith("Office hours only.") and "alternative arrangements" in vehicle)
        return [one(r"we are unable to offer after-hours pick-ups [^.]+\.", pickup),
                one(r"Should you need to drop off [^.]+key drop box\.", drop),
                "Office-hours-only summary and key drop instructions differ. Exact return window unknown."]
    if branch == "invercargill-airport":
        schedule = answer("Hours at GO Rentals Invercargill Airport")
        saturday = one(r"Saturday evening after-hours ends at ((?:0?[1-9]|1[0-2]):[0-5]\dpm)\.", vehicle)
        require(f"Saturdays: the evening after-hours window ends at {saturday}." in schedule
                and "Pre-arranged" in schedule and "before you travel" in schedule
                and "same hours as after hours pick-up" in drop)
        return [schedule, one(r"Check in online or in the GO Rentals app at least \d+ hours before you arrive\.", pickup)]
    require(re.search(r"24(?:/7| hours a day)", drop))
    if branch == "waiheke":
        faq = answer("What are your Waiheke branch hours")
        return [one(r"You will need to check in online or with the GO Rentals app [^.]+after-hours [^.]+\.", faq)]
    return [one(r"All after-hours pick-up and drop-off must be pre-arranged, and a mandatory online check-in will be required\.",
                pickup)]


def parse(page, branch):
    require(page.count("</html>") == 1 and not re.search(r"""rel\s*=\s*['"]?next""", page, re.I))
    require(one(r'rel="canonical" href="([^"]+)"', page) == BASE + branch + "/")
    title = text(one(r"<h1\b[^>]*>.*?</h1>", page)).removeprefix("Car Rental ")
    expected = branch.replace("-", " ").title()
    require(title == expected or title == expected + " Airport")
    card, = [a for a in re.findall(r"<article\b[^>]*>.*?</article>", page, re.S)
             if "Branch address</dt>" in a]
    fields = {}
    landline = None
    for dl in re.findall(r"<dl\b[^>]*>.*?</dl>", card, re.S):
        label = text(one(r"<dt\b[^>]*>.*?</dt>", dl))
        if label == "Branch landline":
            number = text(one(r"<dd\b[^>]*>.*?</dd>", dl))
            require(landline is None and re.fullmatch(r"\+64[0-9]{8}", number.replace(" ", ""))
                    and one(r'href="tel:([^"]+)"', dl).replace(" ", "") == number.replace(" ", ""))
            landline = number
            continue
        if label == "Branch email":
            continue
        require(label not in fields)
        one(r"<dd\b[^>]*>.*?</dd>", dl)
        fields[label] = text(dl).removeprefix(label).strip()
    keys = ["Branch address", "Pick-up & Drop-off", "Office open hours"]
    if branch in ("auckland-airport", "christchurch"):
        keys.append("Shuttle operating hours")
    require(list(fields) == keys)
    address, vehicle, office = [fields[k] for k in keys[:3]]
    shuttle = fields.get("Shuttle operating hours")
    require(re.search(r"\b\d{4}$", address) and expected.split()[0] in address)
    require(re.fullmatch(OFFICE, office) and (shuttle is None or re.fullmatch(OFFICE, shuttle)))
    if branch in ("auckland-airport", "christchurch"):
        require(re.fullmatch(WINDOW + r" pick-up, 24 hrs a day drop-off, 7 days a week\.", vehicle))
    elif branch == "invercargill-airport":
        require(re.match(OFFICE + " Saturday", vehicle))
    elif branch not in ("wellington", "auckland-city", "greymouth"):
        require(vehicle == "24 hrs a day, 7 days a week.")
    conditions = after_hours(branch, page, vehicle)
    if "above number" in " ".join([vehicle, *conditions]).casefold():
        require(landline)
    return dict(branch=title, address=address, branch_landline=landline, office_hours=office,
                pickup_and_dropoff=vehicle,
                shuttle_hours=shuttle, after_hours=conditions)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, expect_json=False)
    require(final == url)
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("branch", choices=BRANCHES, type=branch_slug)
    parser.add_argument("--json", action="store_true")
    try:
        branch = parser.parse_args(argv).branch
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(BASE, OWNER))
    url, source = BASE + branch + "/", INDEX
    try:
        tree = ET.fromstring(fetch_text(INDEX))
        stamp, = [e.findtext("{*}lastmod") for e in tree.findall("{*}url") if e.findtext("{*}loc") == url]
        require(stamp)
        modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        require(modified.tzinfo and modified <= datetime.now(timezone.utc))
        source = url
        row = parse(fetch_text(url), branch)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(source, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError):
        return error_envelope(6, "Cannot verify branch page, hours or edit date", provenance(source, OWNER))
    meta = provenance(url, OWNER, latest_data=stamp)
    warning = NOTICE
    if datetime.now(timezone.utc) - modified > timedelta(days=365):
        warning += " Page edit over a year old. Details may be stale."
    meta.update(date_source=INDEX, timezone="Pacific/Auckland", warning=warning,
                total=1, returned=1, paging_complete=True)
    return result_envelope([row], meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(m["source_url"], data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, "| 1 branch, no paging |", m["source_url"])
        print("Page edited", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["warning"])
        for key, value in data["results"][0].items():
            if isinstance(value, list):
                print("After hours", *value, sep="\n")
            else:
                print(key.replace("_", " ").capitalize(), value or "unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
