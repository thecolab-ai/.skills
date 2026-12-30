#!/usr/bin/env python3
"""Read DOC's annual pass prices, conditions and published exclusions."""
import argparse
import unicodedata
from datetime import datetime, timedelta, timezone
import html.entities
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Department of Conservation (NZ)"
LICENCE = "Crown copyright. CC BY 4.0 with exceptions."
BASE = "https://www.doc.govt.nz/parks-and-recreation/places-to-stay/"
INDEX = "https://www.doc.govt.nz/sitemap.xml"
PAGES = {
    "campsite": BASE + "stay-at-a-campsite/booking-and-paying/campsite-pass/",
    "hut": BASE + "stay-in-a-hut/booking-and-paying/backcountry-hut-pass/",
}
HEADINGS = {
    "campsite": ["General campsite exclusions", "Individual campsite exclusions"],
    "hut": ["Excluded Serviced and Standard huts", "Excluded serviced alpine huts",
            "All private and club huts on DOC managed land", "All sole occupancy accommodation and lodges",
            "All Great Walks huts excluded during Great Walks season", "Huts closed for maintenance or management"],
}
SCOPE = ("Selected DOC conditions. Exclusions can apply to a whole category or season. "
         "Absence from a list leaves coverage unknown. No space or rate guaranteed. "
         "Dates are sitemap edits, not price effective dates.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def edit_date(index, url, now):
    stamp, = [e.findtext("{*}lastmod") for e in index.findall("{*}url") if e.findtext("{*}loc") == url]
    if not stamp:
        raise ValueError("Missing DOC edit date")
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not modified.tzinfo or modified > now:
        raise ValueError("Missing zone or future edit")
    return stamp


def article(page):
    if page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete or paged DOC response")
    intro, = re.findall(r"<doc-introduction-text>(.*?)</doc-introduction-text>", page, re.S)
    body, = re.findall(r'<div class="pagedoc">(.*?)</div>\s*</doc-content-box>', page, re.S)
    # The article is well-formed after conversion of named HTML entities to XML.
    body = re.sub(r"&([a-zA-Z]+);", lambda m: f"&#{html.entities.name2codepoint[m[1]]};", body)
    return " ".join(intro.split()), ET.fromstring("<article>" + body + "</article>")


def text(node):
    value = " ".join("".join(node.itertext()).split())
    if not value:
        raise ValueError("Empty DOC field")
    return value


def pass_details(page, kind, excluded, skipped):
    intro, body = article(page)
    camp = kind == "campsite"
    name = "Campsite Pass" if camp else "Backcountry Hut Pass"
    if name not in intro or excluded.removeprefix("https://www.doc.govt.nz") not in [
            link.get("href") for link in body.iter("a")]:
        raise ValueError("Wrong pass or missing exclusion link")
    if camp:
        table, = body.findall("table")
        columns = [text(c) for c in table.findall("thead/tr/th")]
        if columns != ["Age group", "1 year (365-night) pass"]:
            raise ValueError("Changed Campsite Pass columns")
        period = columns[1]
        pairs = []
        for row in table.findall("tbody/tr"):
            if [c.tag for c in row] != ["th", "td"]:
                raise ValueError("Changed price columns")
            pairs.append((text(row[0]), "".join(row[1].itertext()).strip()))
        labels = ["Adult 18 years plus", "Child/Youth 5-17 years", "Infant 0-4 years"]
    else:
        period, = [text(h) for h in body.findall("h2") if text(h) == "Prices for a 12-month pass"]
        listing, = body.findall("ul")
        pairs = []
        for li in listing:
            label, _, amount = text(li).partition(":")
            pairs.append((label, amount))
        labels = ["Adult (18+ years)", "Child (5 - 17 years)", "Infant (0 - 4 years)"]
    prices = {}
    if [label for label, amount in pairs] != labels:
        raise ValueError("Changed age categories")
    for label, amount in pairs:
        amount = amount.strip()
        if not re.fullmatch(r"\$[1-9]\d*(?:\.\d\d)?|Free", amount):
            skipped.append("price for " + label)
            continue
        prices[label] = amount
    if not prices:
        raise ValueError("No verifiable pass prices")

    paragraphs = []
    heading = None
    for node in body:
        if node.tag in ("h2", "h3"):
            heading = text(node)
        for part in node.iter():
            if part.tag in ("p", "li") and part.find("ol") is None:
                paragraphs.append((heading, text(part)))
    rules = []
    markers = ["up to one month before", "You can cancel your pass", "After 48 hours"]
    scoped = {}
    if camp:
        scoped = dict.fromkeys(("maximum of 7 nights", "for powered campsites", "booking fee will apply",
                                "Email confirmation of your booking"),
                               "For bookable campsites")
        scoped.update(dict.fromkeys(("Non-bookable/self-registration campsites operate",
                                     "On arrival, pass users", "Proof of a Campsite Pass"),
                                    "For non-bookable/self-registration campsites"))
        markers += ["valid for one year from", "Email confirmation of your booking",
                    "Bookable campsites need", "maximum of seven nights", "maximum of 7 nights", "for powered campsites",
                    "booking fee will apply", "Non-bookable/self-registration campsites operate",
                    "On arrival, pass users", "Proof of a Campsite Pass"]
    else:
        markers += ["Te Araroa Trail walkers", "Non-bookable huts operate",
                    "On arrival, pass users", "Proof of a Backcountry Hut Pass"]
    for marker in markers:
        found = [(h, p) for h, p in paragraphs if marker in p]
        if camp and marker in ("valid for one year from", "Email confirmation of your booking") and not found:
            skipped.append(f'condition containing "{marker}"')
            continue
        (heading, rule), = found
        if marker in scoped:
            if heading != scoped[marker]:
                raise ValueError("Changed scope of campsite conditions")
            rule = f"{heading} — {rule}"
        rules.append(rule)
    combined = " ".join(rules)
    if ("cannot be modified" not in combined or "within 48 hours of purchase" not in combined
            or "identification must be available" not in combined or "first-come first-served" not in combined
            or (camp and ("not made a booking" not in combined or "30-day period at a single campsite" not in combined
                          or "not past the first day" not in combined or "at the standard rate" not in combined
                          or "booked online before arrival" not in combined
                          or not re.search(r"\$\d+(?:\.\d\d)? fee per pass user per night", combined)
                          or not re.search(r"\$\d+(?:\.\d\d)? booking fee", combined)))
            or (not camp and "before the effective date" not in combined)):
        raise ValueError("Incomplete pass conditions")
    result = dict(name=name, introduction=intro, period=period, prices_nzd=prices, conditions=rules)
    for heading, paragraph in paragraphs:
        if heading in ("Membership discounts", "Discounts") and "proof of" in paragraph and "membership" in paragraph:
            rules.append(f"{heading} — {paragraph}")
    path = "/parks-and-recreation/places-to-stay/discounts-for-organisations/"
    if any(link.get("href") == path for link in body.iter("a")):
        result["discounts_url"] = "https://www.doc.govt.nz" + path
    return result


def valid_window(window):
    match = re.fullmatch(r"(.+) to (\d{1,2} [A-Za-z]+) inclusive", window)
    if not match:
        return False
    start, end = match.groups()
    try:
        # Use a leap year solely to check day/month pairs in DOC's yearless rules.
        datetime.strptime(end + " 2000", "%d %B %Y")
        if not re.fullmatch(r"(?:Friday before|Tuesday after) Labour weekend \(late October\)", start):
            datetime.strptime(start + " 2000", "%d %B %Y")
    except ValueError:
        return False
    return True


def valid_entry(entry, individual, walks):
    if walks:
        track, sep, window = entry.partition(": ")
        return bool(track.rstrip(":") and sep and (window == "All year" or valid_window(window)))
    if individual and "excluded" in entry:
        site, sep, window = entry.partition(" excluded ")
        return bool(site and sep and valid_window(window))
    return bool(entry)


def exclusions(page, kind, skipped):
    intro, body = article(page)
    for container in (body, *body.iter("ul")):
        if (container.text or "").strip() or any((child.tail or "").strip() for child in container):
            raise ValueError("Unrecognised text outside exclusion entries")
    headings = [text(h) for h in body.findall("h2")]
    if headings != HEADINGS[kind] or "not covered" not in intro:
        raise ValueError("Missing or unexpected exclusion sections")
    # Keep all headings and list text in order, including repeated places and qualifiers.
    sections = {}
    section = None
    region = None
    for node in body:
        if node.tag == "h2":
            if region:
                raise ValueError("Incomplete final region")
            section = text(node)
            sections[section] = []
        elif section is None:
            continue  # Hut page contents links.
        elif node.tag in ("h3", "p"):
            value = text(node)
            if value.endswith(":") or (section == headings[-1] and kind == "hut"):
                sections[section].append(dict(note=value))
                continue
            if region:
                raise ValueError("Missing list for region")
            region = value
        elif node.tag == "ul":
            if region and not len(node):
                sections[section].append(dict(region=region, entries=[]))
                region = None
                continue
            individual = kind == "campsite" and section == headings[1]
            walks = kind == "hut" and section == headings[-2]
            if not region and (individual or (kind == "hut" and not walks)):
                raise ValueError("Missing exclusion region")
            if not node.findall(".//li") or any(el.tag not in ("li", "ul", "a") for el in node.iter()):
                raise ValueError("Missing or changed exclusions")
            entries = []
            for i, li in enumerate(node.iter("li"), 1):
                if li.find("ul") is not None:
                    if len(li) != 1 or (li.text or "").strip() or (li[0].tail or "").strip():
                        raise ValueError("Unexpected text around nested exclusions")
                    continue
                entry = " ".join("".join(li.itertext()).split())
                if not valid_entry(entry, individual, walks):
                    skipped.append(f"{region or section} item {i} ({entry or 'blank'})")
                    continue
                entries.append(entry)
            sections[section].append(dict(region=region, entries=entries))
            region = None
        else:
            raise ValueError("Unknown exclusion format")
    if kind == "hut":
        if ([text(link) for link in body.findall("ul/li/a")] != headings
                or {"note": "Including but not exclusive to:"} not in sections[headings[2]]
                or not any("closed for maintenance or management" in item.get("note", "")
                           for item in sections[headings[-1]])):
            raise ValueError("Missing hut exclusions or qualifications")
    else:
        general = sections[headings[0]]
        words = " ".join(entry for group in general for entry in group.get("entries", []))
        if not all(s in words for s in ("Great Walk", "cabins", "closed for maintenance", "outside open season")):
            raise ValueError("Incomplete general exclusions")
    if region or not all(sections.values()):
        raise ValueError("Empty exclusion group")
    for groups in sections.values():
        if any(group.get("entries") == [] for group in groups) and not any(group.get("entries") for group in groups):
            raise ValueError("No verifiable regional exclusions in section")
    return dict(introduction=intro, sections=sections,
                listed_entries=sum(len(g.get("entries", [])) for groups in sections.values() for g in groups))


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.doc.govt.nz"}, timeout=20, max_bytes=6_000_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.query
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", type=plain, choices=PAGES)
    parser.add_argument("--find", type=plain, help="highlight matching exclusion entries or regions")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    code = 2
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.find is not None and not any(c.isalnum() for c in args.find):
            raise ValueError("Use a place or region for --find")
        code = 6
        skipped = []
        index = ET.fromstring(fetch(INDEX))
        url = PAGES[args.kind]
        excluded = url + url.split("/")[-2] + "-exclusions/"
        now = datetime.now(timezone.utc)
        stamp = edit_date(index, url, now)
        row = pass_details(fetch(url), args.kind, excluded, skipped)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        url = excluded
        changed = edit_date(index, url, now)
        skipped_entries = []
        row["exclusions"] = exclusions(fetch(url), args.kind, skipped_entries)
        skipped.extend(skipped_entries)
        row["exclusions"].update(provenance(url, OWNER, licence=LICENCE, latest_data=changed))
        ex = row["exclusions"]
        if args.find:
            ex["matches"] = [
                dict(section=section, region=group["region"], entry=entry)
                for section, groups in ex["sections"].items() for group in groups
                for entry in group.get("entries", [])
                if args.find in plain(group["region"]) or args.find in plain(entry)
            ]
            if not ex["matches"] and (skipped_entries or any(
                    group.get("entries") == [] for groups in ex["sections"].values() for group in groups)):
                raise ValueError("Cannot verify a match on incomplete data. " + ", ".join(skipped))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, ET.ParseError) as exc:
        message = str(exc) if code == 2 else f"Cannot verify DOC pass data: {exc}"
    else:
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=1, returned=1,
                    paging_complete=True, date_source=INDEX, warning=SCOPE)
        if skipped:
            meta.update(partial=True, skipped=len(skipped), skipped_records=skipped)
            meta["warning"] += f" Skipped {len(skipped)} unverifiable records. " + ", ".join(skipped)
        if args.find and not ex["matches"]:
            meta["warning"] += " No matching exclusion text. Category and seasonal rules can still apply."
        for heading, groups in ex["sections"].items():
            for group in groups:
                if group.get("entries") == []:
                    meta["partial"] = True
                    meta["warning"] += f" No verified exclusions for {group['region']} under {heading}. Coverage unknown."
        for label, value in (("Pass", stamp), ("Exclusions", changed)):
            if now - datetime.fromisoformat(value.replace("Z", "+00:00")) > timedelta(days=365):
                meta["warning"] += f" {label} page over a year old. Current terms unknown."
        if args.json:
            print(json.dumps(result_envelope([row], meta), ensure_ascii=False))
        else:
            print(OWNER, row["name"], row["period"], "NZD", sep=" | ")
            print(meta["source_url"], "edited", stamp, "retrieved", meta["retrieved_at"])
            print(meta["warning"], row["introduction"], sep="\n")
            for label, amount in row["prices_nzd"].items():
                print(label, amount, sep=" | ")
            print(*row["conditions"], sep="\n")
            if "discounts_url" in row:
                print("Organisations entitled to discounts", row["discounts_url"])
            print(ex["source_url"], "edited", changed, "retrieved", ex["retrieved_at"])
            print(ex["introduction"], ex["listed_entries"], "list entries")
            for match in ex.get("matches", []):
                print("Match", match["section"], match["region"] or "", match["entry"], sep=" | ")
            for heading, groups in ex["sections"].items():
                print("\n" + heading)
                for group in groups:
                    print(group.get("note") or group.get("region") or "")
                    for entry in group.get("entries", []):
                        print(" -", entry)
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(url, message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
