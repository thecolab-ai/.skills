#!/usr/bin/env python3
"""Read the ACT Government's free three-year-old preschool partner list."""
import argparse
import unicodedata
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.act.gov.au"
URL = (f"https://{HOST}/education-and-training/early-childhood-and-preschool/"
       "free-three-year-old-preschool/partner-providers-for-free-3-year-old-preschool")
OWNER = "ACT Government"
CREDIT = "© Australian Capital Territory. CC BY 4.0 with exclusions. Extracted and reformatted."
REGIONS = {
    "belconnen": ("Belconnen region", None),
    "central-south": ("Central Canberra region", "South"),
    "central-north": ("Central Canberra region", "North"),
    "gungahlin": ("Gungahlin region", None),
    "tuggeranong": ("Tuggeranong region", None),
    "woden": ("Woden, Weston Creek and Molonglo region", None),
}
NOTICE = ("Free three-year-old preschool partner listings, counted by section. "
          "The same service may appear in multiple sections. Website links unverified. "
          "Vacancies, eligibility, other fees and enrolment unknown.")
DELETED = re.compile(r"<(?:s|strike|del)\b|line-through|\shidden\b|display\s*:\s*none"
                     r"|visibility\s*:\s*(?:hidden|collapse)", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def region_keys(value):
    """Match published headings as well as the short region codes."""
    term = plain(value)
    keys = set()
    for key, (heading, section) in REGIONS.items():
        area = plain(heading).removesuffix(" region")
        labels = {plain(key), area, plain(heading)}
        if section:
            labels.add(f"{area} {plain(section)}")
        if term in labels:
            keys.add(key)
    if not keys:
        raise Invalid("Choose a directory region or one of " + ", ".join(REGIONS))
    return keys


def listing(item, key):
    match = re.fullmatch(r'<li\b[^>]*>\s*<a href="([^"]+)"(?: target="_blank")?>([^<]+)</a>\s*</li>', item)
    if not match or DELETED.search(item) or not clean(item) or "\ufffd" in clean(item):
        raise ValueError("Missing or changed listing")
    href = html.unescape(match[1])
    link, _, query = href.partition("?")
    if (not re.fullmatch(r"https?://(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(?:/[a-zA-Z0-9./_%-]*)?", link)
            or any(not (k.startswith("utm_") or k in ("gad_source", "gad_campaignid", "gclid"))
                   for k, _ in parse_qsl(query, keep_blank_values=True))):
        raise ValueError("Unrecognised provider link")
    region, section = REGIONS[key]
    return dict(name=clean(item), region=region, section=section, provider_url=link)


def parse(page, now):
    page = visible_html(page, retain_hidden=r'<li\b')
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if (page.count("</html>") != 1 or re.search(r"""rel\s*=\s*['"]?next\b|class="[^"]*pagination|>\s*Load more""", page, re.I)):
        raise ValueError("Incomplete or paginated partner list")
    stamp, = re.findall(r'property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    visible, = re.findall(r"Last updated:\s*([^<]+)</span>", page)
    if (modified.tzinfo is None or modified.utcoffset() != modified.astimezone(now.tzinfo).utcoffset()
            or datetime.strptime(visible.strip(), "%d %B %Y").date() != modified.date()
            or modified > now):
        raise ValueError("Future or conflicting update dates")
    main, = re.findall(r"<h1\b[^>]*>Partner providers for free three-year-old preschool</h1>(.*?)</main>", page, re.S)
    groups = []
    region = section = None
    # Keep headings and lists in source order. Central Canberra has two subheadings.
    for block in re.findall(r"<h2\b[^>]*>.*?</h2>|<h3\b[^>]*>.*?</h3>|<ul\b[^>]*>.*?</ul>", main, re.S):
        if DELETED.search(block.split(">", 1)[0]):
            raise ValueError("Withdrawn directory section")
        if block.startswith("<h"):
            if DELETED.search(block):
                raise ValueError("Withdrawn region label")
            if block.startswith("<h2"):
                region, section = clean(block), None
            else:
                section = clean(block)
        else:
            groups.append(((region, section), block))
    if ([key for key, _ in groups] != list(REGIONS.values())
            or main.count("<h2") != 5 or main.count("<h3") != 2
            or main.count("<ul") != len(groups) or main.count("</ul>") != len(groups)):
        raise ValueError("Changed region headings or missing section")
    rows, skipped, empty = [], [], []
    for key, (_, block) in zip(REGIONS, groups):
        items = re.findall(r"<li\b[^>]*>.*?</li>", block, re.S)
        if re.fullmatch(r"<ul\b[^>]*>\s*</ul>", block):
            empty.append(key)
            continue
        if not items:
            raise ValueError(f"Unrecognised list in {key}")
        if len(items) != block.count("<li") or len(items) != block.count("</li>"):
            raise ValueError(f"Incomplete listing structure in {key}")
        for pos, item in enumerate(items, 1):
            try:
                rows.append(listing(item, key))
            except ValueError as exc:
                skipped.append(dict(group=key, position=pos, name=clean(item) or f"{key} entry {pos}", reason=str(exc)))
    if empty and re.search(r"unavailable|unable to load|maintenance|access denied|[?&]page=", main, re.I):
        raise ValueError("Unverified empty region")
    if len(rows) + len(skipped) != len(re.findall(r"<li\b", main)):
        raise ValueError("Missing or unassigned partner entries")
    return stamp, rows, skipped, empty


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=20, max_bytes=500000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Part of the published service name")
    parser.add_argument("--region", help="published heading or code: " + ", ".join(REGIONS))
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        keys = region_keys(args.region) if args.region is not None else set(REGIONS)
        groups = {REGIONS[key] for key in keys}
        term = plain(args.name or "")
        if args.name is not None and not term:
            raise Invalid("Enter nonblank name text")
        page = fetch_text(URL)
        now = datetime.now(ZoneInfo("Australia/Sydney"))
        stamp, rows, skipped, empty = parse(page, now)
        notice = NOTICE
        if (now - datetime.fromisoformat(stamp)).days > 365:
            notice += " Directory over a year old. Entries may be stale."
        if empty:
            notice += " Empty lists in " + ", ".join(empty) + ". Providers there are unknown."
        matches = [r for r in rows if term in plain(r["name"])
                   and (r["region"], r["section"]) in groups]
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=stamp)
        meta.update(total=len(rows)+len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped or empty), empty_regions=empty, skipped_count=len(skipped), skipped=skipped, notice=notice)
        if not matches:
            if keys.issubset(empty):
                meta["notice"] += " No providers listed for the selected regions. Availability unknown."
                return result_envelope([], meta)
            if any(item["group"] in keys for item in skipped):
                return error_envelope(6, "Skipped entries may match the filters.", meta)
            return error_envelope(2, "No matching readable partner listing. Availability unknown.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Cannot fetch directory. Try an Australian connection. {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify ACT preschool list ({exc})", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if m.get("empty_regions"):
            print("Empty region lists", ", ".join(m["empty_regions"]), file=sys.stderr)
        if m.get("skipped"):
            print("Unknown entries", m["skipped"], file=sys.stderr)
    else:
        print("{licence}\n{source_url}\nUpdated {latest_data} | retrieved {retrieved_at} | {returned} of {total}".format(**m))
        print(m["notice"])
        if m["skipped"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["name"], row["region"] + (" / " + row["section"] if row["section"] else ""),
                  row["provider_url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
