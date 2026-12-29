#!/usr/bin/env python3
"""Look up NSW licensed wildlife rehabilitation groups by name, area or speciality."""
import argparse
import html
import unicodedata
from datetime import datetime, timedelta
from html import unescape
import json
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = ("https://www.environment.nsw.gov.au/topics/animals-and-plants/native-animals/"
       "rehabilitating-native-animals/licensed-wildlife-rehabilitation-providers-in-nsw")
OWNER = "State of New South Wales (Department of Climate Change, Energy, the Environment and Water)"
NOTE = ("Literal directory matches only. Areas can include exclusions or omit individual towns. "
        "Check the published restrictions. Service availability and individual verification dates unknown.")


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
    return " ".join(unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def link(item):
    href = re.search(r'<a\b[^>]*\bhref="([^"]+)"', item)
    if not href:
        raise ValueError("Missing link")
    url = urljoin(URL, unescape(href[1]))
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None:
        raise ValueError("Unexpected link")
    return url


def group(name, body):
    details = re.fullmatch(
        r'\s*<ul\b[^>]*>(.*?)</ul>\s*<h[34]\b[^>]*>\s*Species speciality\s*</h[34]>\s*'
        r'(<(?:p|ul)\b[^>]*>.*?</(?:p|ul)>)\s*(?:</div>\s*)*', body, re.S)
    if not name or not details or "</ul>" in details[1]:
        raise ValueError("Missing group or changed layout")
    phones = []
    area = website = website_label = map_url = None
    items = re.findall(r"<li\b[^>]*>(.*?)</li>", details[1], re.S)
    if len(items) != details[1].count("<li") or len(items) != details[1].count("</li>"):
        raise ValueError("Incomplete contact fields")
    for item in items:
        label, _, value = clean(item).partition(":")
        value = value.strip()
        if label == "Phone" and len(re.findall(r"\d", value)) >= 6:
            phones.append(value)
        elif label == "Website" and not website:
            website = link(item)
            website_label = value
        elif label == "Area" and not area:
            area = value
            if "<a " in item:
                map_url = link(item)
        elif label not in ("Address", "Postal address", "Email"):
            raise ValueError("Unrecognised or repeated contact field")
    species = [clean(x) for x in re.findall(r"<(?:p|li)\b[^>]*>(.*?)</(?:p|li)>", details[2], re.S)]
    if len(species) != details[2].count("<li") + details[2].count("<p"):
        raise ValueError("Incomplete specialities")
    if not area or not species or not all(species) or not (phones or website):
        raise ValueError("Missing area, specialities or contacts")
    mismatch = False
    if website and website_label:
        # A visible label is free text. Brackets in it can break URL parsing
        # even when the actual link and all other contacts are readable.
        try:
            label_host = urlsplit(website_label if "://" in website_label else "//" + website_label).hostname
        except ValueError:
            mismatch = True
        else:
            if label_host and "." in label_host:
                mismatch = label_host.removeprefix("www.") != urlsplit(website).hostname.removeprefix("www.")
    return dict(name=name, phones=phones, website=website, website_label=website_label,
                website_host_mismatch=mismatch, area=area, map_url=map_url, specialities=species)


def before_exclusion(value):
    return re.split(r"\b(?:except|excluding|excludes)\b", plain(value), maxsplit=1)[0]


class PageLinks(HTMLParser):
    has_next = False

    def handle_starttag(self, tag, attrs):
        if tag in {"a", "area", "link"}:
            for name, value in attrs:
                if name == "rel" and value and "next" in value.lower().split():
                    self.has_next = True


def has_next_page(page):
    links = PageLinks()
    try:
        links.feed(page)
        links.close()
    except AssertionError as exc:
        raise ValueError("Malformed HTML declaration") from exc
    return links.has_next


def parse(page, today):
    stamps = re.findall(r'<time\b[^>]*datetime="([\d-]+)"[^>]*>\s*Updated\b', page)
    section = re.search(r"<h2\b[^>]*>Licensed wildlife rehabilitation groups list</h2>(.*?)</section>", page, re.S)
    if (len(stamps) != 1 or not section or "</html>" not in page or
            has_next_page(page) or "pager__item--next" in page.lower()):
        raise ValueError("Missing date, changed directory or incomplete page")
    updated = datetime.strptime(stamps[0], "%Y-%m-%d").date()
    if updated > today:
        raise ValueError("Future update date")
    warning = NOTE
    if today - updated > timedelta(days=365):
        warning += " Possibly stale. Directory last updated over a year ago."
    blocks = re.split(r"<h3\b[^>]*>(?!\s*Species speciality\s*</h3>)", section[1])[1:]
    rows, skipped = [], []
    for i, block in enumerate(blocks, 1):
        heading, _, body = block.partition("</h3>")
        name = clean(heading) if body else ""
        try:
            rows.append(group(name, body))
        except ValueError as exc:
            skipped.append(dict(position=i, name=name or None, reason=str(exc)))
    if not rows:
        raise ValueError("No readable groups")
    return rows, dict(latest_data=updated.isoformat(), attribution=f"© {OWNER} {updated.year}",
                      warning=warning, total=len(blocks), paging_complete=True,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=["www.environment.nsw.gov.au"], timeout=12, max_bytes=1_000_000, expect_json=False)
    target, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != target.scheme or actual.hostname != target.hostname
            or actual.path.removesuffix("/") != target.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", nargs="?", help="Group name fragment")
    parser.add_argument("--area", help="Literal text in the area field, including exclusions")
    parser.add_argument("--species", help="explicit speciality text before exclusions, e.g. koala")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if any(s is not None and not plain(s) for s in (args.name, args.area, args.species)):
            raise Invalid("Supply non-blank search text")
        zone = ZoneInfo("Australia/Sydney")
        page = fetch_page(URL)
        rows, info = parse(page, datetime.now(zone).date())
        matches = [r for r in rows if all(not term or plain(term) in plain(r[key])
                                         for key, term in (("name", args.name), ("area", args.area)))]
        if args.species:
            term = re.compile(r"\b" + re.escape(plain(args.species)))
            matches = [r for r in matches if any(term.search(before_exclusion(s)) for s in r["specialities"])]
            info["warning"] += " Only explicitly named specialities matched. Broad descriptions may also apply."
        for row in matches:
            row["area_match_in_exclusion"] = bool(args.area and plain(args.area) not in before_exclusion(row["area"]))
        if any(r["area_match_in_exclusion"] for r in matches):
            info["warning"] += " Some area matches occur only in exclusion wording."
        if any(r["website_host_mismatch"] for r in matches):
            info["warning"] += " A displayed website could not be matched to its link. Both are unverified."
        meta = dict(provenance(URL, OWNER, licence="CC BY 4.0 with exclusions"), returned=len(matches), **info)
        if not matches:
            if info["partial"]:
                return error_envelope(6, "No verified match in partial directory", meta)
            return error_envelope(2, "No literal match. Coverage unknown.", meta)
        return result_envelope(matches, meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Install system IANA time zone data for Australia/Sydney", provenance(URL, OWNER))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify NSW directory ({exc})", provenance(URL, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['returned']} of {m['total']} groups | updated {m['latest_data']}")
        print(m["warning"])
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], m["skipped"])
        for row in doc["results"]:
            print(row["name"], " | ".join(row["phones"]) or "Phone unknown", row["website"] or "Website unknown", sep=" | ")
            if row["website_host_mismatch"]:
                print("  Unverified website label:", row["website_label"])
            print("  Area (match in exclusion)" if row["area_match_in_exclusion"] else "  Area",
                  row["area"], row["map_url"] or "")
            print("  Specialities", " / ".join(row["specialities"]))
        print(m["attribution"], URL, "retrieved", m["retrieved_at"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
