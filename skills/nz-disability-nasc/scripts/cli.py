#!/usr/bin/env python3
"""Read the Disability Support Services needs assessment provider directory."""
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.disabilitysupport.govt.nz"
URL = "https://www.disabilitysupport.govt.nz/disabled-people/assessment-and-funding/needs-assessment-services"
OWNER = "Ministry of Social Development, Disability Support Services"
LICENCE = "Crown copyright, CC BY 4.0 with exclusions. Extracted and reformatted."
NOTICE = ("Published NASC contact text only. Verify disputed fields with the provider before use. "
          "Missing addresses are unknown. No confirmation of currency, eligibility or service boundaries.")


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fold(text):
    return "".join(c for c in plain(text) if c.isalnum())


def unavailable(fragment):
    """Check individual fields before removing markup, including explicit inline hiding."""
    return re.search(r"""<(?:del|s|strike)\b|<[^>]*(?:\shidden\b|aria-hidden\s*=\s*['"]?true|"""
                     r"""line-through|display\s*:\s*none|visibility\s*:\s*hidden)""", fragment, re.I)


def contact(items, label, scheme, problems):
    values = [item for item in items if clean(item).startswith(label + ":")]
    if len(values) != 1:
        problems.append(f"{label} missing or repeated")
        return None
    item, = values
    value = clean(item).split(":", 1)[1].strip()
    if not value or "�" in value or unavailable(item):
        problems.append(f"{label} unreadable")
        return None
    if ((scheme == "tel:" and not re.search(r"\d(?:[ ()-]*\d){6}", value))
            or (scheme == "mailto:" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value))):
        problems.append(f"{label} format unverified")
    links = re.findall(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', item, re.S)
    if len(links) != item.count("<a "):
        problems.append(f"{label} link unreadable")
    for href, text in links:
        target = unquote(html.unescape(href).split("?")[0])
        printed = clean(text)
        if not target.lower().startswith(scheme):
            problems.append(f"{label} link type changed")
            continue
        target = target[len(scheme):]
        if scheme == "tel:":
            same = re.sub(r"\D", "", printed) == re.sub(r"\D", "", target)
        else:
            same = printed.casefold() == target.casefold()
        if not same:
            problems.append(f"{label} link disagrees with displayed text. Unverified.")
    return value


class WebsiteContext(HTMLParser):
    """Track explicitly hidden containers still open at the website paragraph."""
    def __init__(self):
        super().__init__()
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "hr", "img", "input", "source", "wbr"):
            return
        if tag in self.hidden or tag == "template" or unavailable(self.get_starttag_text()):
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()


def website(details, problems):
    paragraphs = [p for p in re.findall(r"<p\b[^>]*>.*?</p>", details, re.S)
                  if clean(p).startswith("Website:")]
    if not paragraphs:
        return None
    # Only emit direct public links. Some entries use personal tracking redirects.
    # The decorative external-link SVG is aria-hidden even on visible links.
    context = WebsiteContext()
    context.feed(details.partition(paragraphs[0])[0])
    context.close()
    markup = re.sub(r"<svg\b.*?</svg>", "", paragraphs[0], flags=re.S)
    links = re.findall(r'<a\b[^>]*\shref="([^"]+)"[^>]*>(.*?)</a>', markup, re.S)
    if (len(paragraphs) == len(links) == 1 and clean(links[0][1])
            and not context.hidden and not unavailable(markup)):
        url = html.unescape(links[0][0])
        if re.fullmatch(r"https?://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?:/[^\s?\\#�]*)?", url):
            return url
    problems.append("Direct website link unavailable")
    return None


def provider(block, island):
    place, = re.findall(r"<h3\b[^>]*>.*?</h3>", block, re.S)
    name, = re.findall(r"<h4\b[^>]*>.*?</h4>", block, re.S)
    if unavailable(name + place) or not clean(name) or not clean(place) or "�" in place + name:
        raise ValueError("Unreadable provider")
    details, contacts = block.split("<p>Contact details:</p>")
    items = re.findall(r"<li\b[^>]*>.*?</li>", contacts, re.S)
    problems = []
    addresses = []
    if "Address:" in details:
        snippet = details.split("Address:", 1)[1]
        addresses = [clean(snippet)] if "<li" not in snippet else [
            clean(v) for v in re.findall(r"<li\b[^>]*>(.*?)</li>", snippet, re.S)]
        # Include the address paragraph attributes but exclude earlier website icons.
        start = details.rfind("<p", 0, details.index("Address:"))
        markup = details[start:] if start >= 0 else snippet
        if unavailable(markup) or not addresses or any(not v or "�" in v for v in addresses):
            problems.append("Address unreadable")
            addresses = []
    if len(items) != 2 or clean(contacts) != " ".join(clean(v) for v in items):
        problems.append("Unexpected contact fields")
    phone = contact(items, "Phone", "tel:", problems)
    email = contact(items, "Email", "mailto:", problems)
    return dict(island=island, area=clean(place), provider=clean(name), addresses=addresses or None,
                displayed_phone=phone, displayed_email=email, website=website(details, problems), issues=problems)


class PaginationCheck(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag in ("a", "area", "link"):
            for name, value in attrs:
                if name == "rel" and value and "next" in value.casefold().split():
                    raise ValueError("Paged directory")


def parse(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "<!--" in page or "</html>" not in page or re.search(r"[?&]page=", page, re.I):
        raise ValueError("Incomplete or paged directory")
    pagination = PaginationCheck()
    pagination.feed(page)
    pagination.close()
    stamp, = re.findall(r'Updated on <time datetime="([^"]+)">([^<]+)</time>', page)
    updated = datetime.strptime(stamp[1], "%d %B %Y").date()
    if updated.isoformat() != stamp[0][:10] or updated > today:
        raise ValueError("Unknown directory update")
    _, body = page.split('id="north-island-nasc-services"></a>North Island NASC services</h2>')
    body, sep, _ = body.partition('<nav class="prev-next-links"')
    if not sep:
        raise ValueError("Missing directory boundary")
    north, south = body.split('<h2><a id="south-island-services"></a>South Island services</h2>')
    rows, skipped = [], []
    for island, section in (("North Island", north), ("South Island", south)):
        if not section.strip():
            skipped.append(f"{island} section blank. Coverage unknown.")
            continue
        if "<h2" in section:
            raise ValueError("Unexpected directory section")
        intro, *parts = re.split(r"(?=<h3\b)", section)
        if not parts or "<h4" in intro or "Contact details:" in intro:
            raise ValueError("Missing or incomplete area headings")
        for i, block in enumerate(parts, 1):
            try:
                rows.append(provider(block, island))
            except ValueError:
                label = clean(block.partition("</h3>")[0]) if "</h3>" in block else ""
                skipped.append(f"{island} entry {i} {label}".strip())
    if not rows:
        raise ValueError("No readable provider entries")
    return updated.isoformat(), rows, skipped, (today - updated).days > 365


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="text in area, organisation or listed address")
    parser.add_argument("--island", choices=["north", "south"])
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = fold(args.search or "")
        if args.search is not None and not term:
            raise Invalid("Enter nonblank place or provider text")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=700000,
                                            expect_json=False)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected directory redirect")
        page = raw.decode("utf-8", "replace")
        updated, rows, skipped, old = parse(page, datetime.now(NZ).date())
        matches = [r for r in rows if not args.island or r["island"].lower().startswith(args.island)]
        if term:
            for row in matches:
                fields = [k for k in ("area", "provider") if term in fold(row[k])]
                if any(term in fold(address) for address in row["addresses"] or []):
                    fields.append("addresses")
                row["matched_fields"] = fields
            matches = [r for r in matches if r["matched_fields"]]
            # An address such as Mt Wellington can be outside the named region.
            matches.sort(key=lambda r: "area" not in r["matched_fields"])
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated)
        meta.update(total=len(rows), returned=len(matches), paging_complete=True, notice=NOTICE,
                    skipped_count=len(skipped), skipped=skipped, update_over_year_old=old,
                    partial=bool(old or skipped or any(r["issues"] for r in matches)))
        if not matches:
            if skipped or any("Address unreadable" in r["issues"] for r in rows):
                raise ValueError("No verified match in incomplete directory")
            raise Invalid("No matching NASC entry. Omit filters to list all published areas.")
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify NASC directory ({exc})", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "updated", m["latest_data"], m["returned"], "of", m["total"], "readable entries on one page")
        print(m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["update_over_year_old"]:
            print("Directory update over a year old")
        for row in data["results"]:
            print(row["island"], row["area"], row["provider"], sep=" | ")
            if "matched_fields" in row:
                print("Matched", ", ".join(row["matched_fields"]))
            for issue in row["issues"]:
                print("Warning", issue)
            print("Address", *(row["addresses"] or ["unknown"]), sep=" | ")
            if row["website"]:
                print("Listed website", row["website"])
            print("Displayed phone", row["displayed_phone"] or "unknown", "| email", row["displayed_email"] or "unknown")
        print(URL, "retrieved", m["retrieved_at"], LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
