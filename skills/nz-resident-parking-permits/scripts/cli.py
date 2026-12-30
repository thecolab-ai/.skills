#!/usr/bin/env python3
"""Read one NZ council's resident parking permit fees."""
import argparse
from collections import Counter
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
    "dunedin": ("Dunedin City Council", "https://www.dunedin.govt.nz/services/parking/parking-permits/residents-parking"),
    "auckland": ("Auckland Transport", "https://at.govt.nz/driving-and-parking/parking-permits/resident-parking-permits-coupons/resident-parking-zones"),
}

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)
PAGE_LINK = re.compile(r"""<a\b[^>]*\shref\s*=\s*["']?[^"'\s>]*(?:\?|&(?:amp;)?)page=\d""", re.I)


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
        raise ValueError("Incomplete, changed or out-of-period parking permit page. Fees unknown.")


def unavailable(raw):
    return re.search(r"<(?:del|s|strike)\b|line-through|\ufffd|\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden",
                     raw, re.I)


def conditions_text(raw):
    require(not unavailable(raw))
    return clean(raw)


def complete(page):
    require(page.count("</html>") == 1 and not NEXT_LINK.search(page) and not PAGE_LINK.search(page))


def dunedin(page, today):
    complete(page)
    stamp, = re.findall(r'class="article-date">Last updated: ([^<]+)</div>', page)
    modified = datetime.strptime(stamp, "%d %b %Y %I:%M%p").date()
    require(modified <= today)
    year = today.year - (today.month < 7)
    period = f"{year}/{str(year+1)[-2:]}"
    block, = re.findall(r"<h2>Resident Parking Permit fees</h2>(.*?)</table>", page, re.S)
    require(block.count("<table") == 1)
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", block, re.S)
    require(len(rows) > 2 and block.count("<tr") == block.count("</tr>") == len(rows))
    require(not unavailable(re.sub(r"<tr\b[^>]*>.*?</tr>", "", block, flags=re.S)))
    require(not re.search(r"<td\b", rows[0]))
    require(conditions_text(rows[0]) == period + " (GST Inclusive)" and rows[0].count("<th") == 2)
    require(plain(conditions_text(rows[1])) == "residents parking")
    terms, = re.findall(r"<h4>Permit period</h4>(.*?)<h4>Fees conditions</h4>", page, re.S)
    conditions = conditions_text(terms)
    require("Annual permits expire on 30 June" in conditions and "6-months July" in conditions)
    require("6-months January" in conditions and "31 December" in conditions and "automatic renewals" in conditions)
    conditions += " GST inclusive. No separate July–December price identified."
    payments = re.findall(r"<h4>Fees conditions</h4>((?:\s*<p\b[^>]*>.*?</p>)+)", page, re.S)
    if payments:
        payment, = payments
        conditions += " " + conditions_text(payment)
    refund = re.findall(r"<h4>Refunds</h4>(<p>.*?</p>)", page, re.S)
    labels = [
        "Replacement Permit",
        f"Residents' parking permit (applied 1 January {year+1} to 30 June {year+1}) up to 6 months",
        f"Residents' parking permit (applied 1 July {year} to 30 June {year+1}) up to 12 months",
        "Residents’ parking permit (annually)",
        "Refund if you move on during the year",
    ]
    parsed = []
    for raw in rows[2:]:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
        label = clean(cells[0]) if cells else ""
        intact = (len(cells) == raw.count("<td") == raw.count("</td>") == 2
                  and "<th" not in raw and not unavailable(raw))
        parsed.append((label, clean(cells[1]) if intact else ""))
    counts = Counter(plain(label) for label, amount in parsed)
    expected = {plain(label) for label in labels}
    fees, skipped = [], []
    for i, (label, amount) in enumerate(parsed, 1):
        credit = plain(label) == plain(labels[-1])
        money = (r"-" if credit else "") + r"\$[0-9]+\.[0-9]{2}"
        if (counts[plain(label)] != 1 or plain(label) not in expected or not re.fullmatch(money, amount)
                or (credit and (len(refund) != 1 or unavailable(refund[0]) or "partial refund up to" not in clean(refund[0])))):
            skipped.append(f"row {i} / {label or 'unknown charge'}")
            continue
        fees.append(dict(charge=label, fee_nzd=amount, condition=clean(refund[0]) if credit else None))
    missing = [label for label in labels if not counts[plain(label)]]
    if len(parsed) < len(labels):
        skipped.extend("missing / " + label for label in missing[:len(labels) - len(parsed)])
    require(fees)
    return fees, dict(latest_data=period, page_updated=modified.isoformat(), conditions=conditions), skipped


def updated(page, today):
    complete(page)
    (iso, display), = re.findall(r'<time datetime="([^"]+)">([^<]+)</time>', page)
    stamp = datetime.strptime(display, "%d/%m/%Y").date()
    require(stamp.isoformat() == iso and stamp <= today)
    return iso


def normalise(value):
    value = re.sub(r"^(?:saint|st\.) ", "st ", plain(value))
    return re.sub(r"^mt\.? ", "mount ", value)


def slug_name(value):
    return " ".join(value.casefold().replace("’", "'").split()).replace("saint ", "st ")


def renewal(page, zone, today):
    stamp = updated(page, today)
    title, = re.findall(r"<title>(.*?) residential parking zone</title>", page)
    require(normalise(clean(title)) == normalise(zone))
    section, = re.findall(r"(<h2\b[^>]*>Annual renewal date</h2>.*?)(?=<h2\b)", page, re.S)
    require(not unavailable(section))
    paragraph, = [clean(p) for p in re.findall(r"<p\b[^>]*>.*?</p>", section, re.S)
                  if re.search(r"annual renewal date(?::| is) ", clean(p))]
    match = re.fullmatch(r"(.+?)(?:['’]s)? annual renewal date(?::| is) ([0-9]+ [A-Za-z]+)\.", paragraph)
    require(match)
    # AT's title and directory use Parnell, but the date paragraph drops one l.
    name = normalise(match[1]).replace("parnel central", "parnell central")
    require(name == normalise(zone))
    datetime.strptime(match[2] + " 2000", "%d %B %Y")
    notes = [clean(m[0]) for m in re.finditer(r"<(p|li)\b[^>]*>.*?</\1>", section, re.S)
             if plain(clean(m[0])).startswith("permit applications ")]
    return dict(zone=zone, annual_renewal=match[2], zone_updated=stamp, permit_application_notes=notes)


def auckland(page, today):
    stamp = updated(page, today)
    block, = re.findall(r"(<p>Permits are valid until .*?)<h2\b[^>]*>Suburbs with residential parking</h2>", page, re.S)
    text = conditions_text(block)
    amount, = re.findall(r"Each permit application costs (\$[0-9]+(?:\.[0-9]{2})?) "
                         r"\(this is a flat admin fee\) regardless of when you apply\.", text)
    require("This is now managed by Auckland Council" in page and "cap" in text)
    require(text.count("$") == 1 and "valid until the zone's annual renewal date." in text
            and "re-apply every year" in text)
    listing, = re.findall(r"Suburbs with residential parking</h2>(.*?)Permit caps and allocation</h2>", page, re.S)
    items = re.findall(r"<li\b[^>]*>.*?</li>", listing, re.S)
    if not items:
        require(re.fullmatch(r"\s*<ul>\s*</ul>\s*<h2>\s*", listing))
    require(len(items) == listing.count("<li") == listing.count("</li>") and "</ul>" in listing)
    require(not unavailable(re.sub(r"<li\b[^>]*>.*?</li>", "", listing, flags=re.S)))
    zones, skipped = {}, []
    if not items:
        skipped.append("Auckland zone directory missing. Renewal dates unknown.")
    names = Counter(slug_name(clean(item)) for item in items)
    for i, item in enumerate(items, 1):
        label = clean(item)
        slug = slug_name(label).replace(" ", "-").replace("'", "-")
        links = re.findall(r'href="([^"]+)"', item)
        if (not re.fullmatch("[a-z-]+", slug) or unavailable(item) or names[slug_name(label)] != 1
                or len(links) != 1 or not links[0].split("?")[0].rstrip("/").endswith("/" + slug + "-resident-parking")):
            skipped.append(f"zone {i} / {label or 'unknown'}")
            continue
        slug = slug.replace("st-mary-s-bay", "st-marys-bay")
        zones[label] = SOURCES["auckland"][1] + "/" + slug + "-resident-parking"
    fees = [dict(charge="Flat admin fee per permit application regardless of application date",
                 fee_nzd=amount, condition="Valid until the zone's annual renewal date. Reapply annually.")]
    details = dict(latest_data=stamp, page_updated=stamp, zones=list(zones), zone_total=len(items),
                   conditions="Managed by Auckland Council. GST and fee commencement date unspecified. Zone caps apply.")
    return fees, details, skipped, zones


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000)
    # Older AT directory links redirect to the current path with the same zone slug.
    current = SOURCES["auckland"][1]
    legacy = current.replace("/driving-and-parking/", "/driving-parking/")
    expected = url.rstrip("/")
    if expected.startswith(legacy + "/"):
        expected = current + expected[len(legacy):]
    if final not in (url, expected, expected + "/"):
        raise ValueError("Unexpected redirect away from the requested page.")
    page = re.sub(r"<!--.*?-->", "", body.decode("utf-8"), flags=re.S)
    require("<!--" not in page)
    return page


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=normalise)
    parser.add_argument("--zone", type=normalise, help="exact Auckland zone from the directory")
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["dunedin"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        if args.zone is not None and (not args.zone or args.council != "auckland"):
            raise InvalidInput("Use --zone with an Auckland residential parking zone.")
        page = fetch(url)
        today = datetime.now(NZ).date()
        if args.council == "dunedin":
            fees, details, skipped = dunedin(page, today)
            rights = "© Dunedin City Council. Reuse upon request with acknowledgement."
        else:
            fees, details, skipped, zones = auckland(page, today)
            rights = "© Auckland Transport. Personal non-commercial use."
            if args.zone:
                matches = [name for name in zones if normalise(name) == args.zone]
                if not matches and skipped:
                    raise ValueError("Unreadable zone may match")
                if not matches:
                    raise InvalidInput("Unknown or unavailable zone. Available zones include " + ", ".join(zones))
                renewals = []
                for selected in matches:
                    link = zones[selected]
                    record = dict(zone_url=link, zone=selected)
                    try:
                        record.update(renewal(fetch(link), selected, today))
                    except (ValueError, nzfetch.FetchError) as exc:
                        skipped.append(f"{selected} renewal date unknown ({exc or 'changed page'})")
                    renewals.append(record)
                if len(renewals) == 1:
                    details.update(renewals[0])
                else:
                    details["renewals"] = renewals
        meta = provenance(url, owner, latest_data=details.pop("latest_data"), licence=rights)
        meta.update(details, currency="NZD", timezone="Pacific/Auckland", returned=len(fees),
                    total=len(fees) + (len(skipped) if args.council == "dunedin" else 0),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, paging_complete=True)
        return result_envelope(fees, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify resident permit fees: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m["latest_data"], "(NZ)")
        print(m["returned"], "of", m["total"], "fees in NZD.", m["conditions"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["page_updated"]:
            print("Page updated", m["page_updated"])
        for row in data["results"]:
            print(row["charge"], row["fee_nzd"], row["condition"] or "", sep=" | ")
        if "zones" in m:
            print("Zones", len(m["zones"]), "of", m["zone_total"], ", ".join(m["zones"]))
        for zone in m.get("renewals", [m] if "zone_url" in m else []):
            print("Annual renewal", zone["zone"], zone.get("annual_renewal", "unknown"), zone["zone_url"],
                  "updated", zone.get("zone_updated", "unknown"))
            for note in zone.get("permit_application_notes", []):
                print("Published zone note (availability unverified):", note)
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
