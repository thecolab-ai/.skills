#!/usr/bin/env python3
"""Read advertised listings and selected sold cards from Mortgagee Sales Specialists."""
import unicodedata
import argparse
import html
import json
import re
import sys
from urllib.parse import urlsplit
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Mortgagee Sales Specialists"
URL = "https://mortgageespecialists.co.nz/listings"
LICENCE = "Personal non-commercial reference only without prior written consent"
NOTE = ("One team's listings and sold selection. Page date and availability unknown. "
        "Advertised dates may have passed or changed. Confirm independently. "
        "Includes other sale types. No sale prices or confirmed sale dates.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8", "replace")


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


def clean(text):
    value = " ".join(html.unescape(text).split())
    if not value:
        raise ValueError("Empty listing field.")
    return value


def event(terms, now):
    if terms == "Price by Negotiation":
        return None, None
    if terms.startswith("Auction: "):
        stamp = datetime.strptime(terms, "Auction: %I:%M%p %a %d %B %Y")
        if stamp.strftime("%a") != terms.split()[2]:
            raise ValueError("Auction weekday mismatch.")
    elif terms.startswith("Tender Closes: "):
        stamp = datetime.strptime(terms, "Tender Closes: %d %B %Y, %I:%M %p")
    else:
        raise ValueError("Unrecognised advertised terms.")
    stamp = stamp.replace(tzinfo=nztime.NZ)
    return stamp.isoformat(), stamp < now


def field(card, name):
    text, = re.findall(rf'<(?:h3|div) class="{name}">([^<]+)</(?:h3|div)>', card)
    return clean(text)


def listing(kind, link, card, now):
    prefix = kind + "-card-"
    badge = field(card, "sold-badge" if kind == "sold" else "current-card-badge")
    if (badge == "Sold") != (kind == "sold"):
        raise ValueError("Sale section and badge disagree.")
    features, = re.findall(rf'<div class="{prefix}meta">(.*?)</div>', card, re.S)
    if not re.fullmatch(r"(?:\s*<span>[^<]+</span>)+\s*", features):
        raise ValueError("Unexpected property details.")
    row = dict(badge=badge, title=field(card, prefix + "title"), address=field(card, prefix + "address"),
               details=[clean(v) for v in re.findall(r"<span>([^<]+)</span>", features)], url=link)
    if kind == "current":
        terms = field(card, prefix + "auction")
        stamp, past = event(terms, now)
        row.update(terms=terms, advertised_event=stamp, event_time_passed=past, availability=None)
    return row


def cards(page, kind, now):
    # The sold grid uses a CTA comment as its closing boundary.
    page = re.sub(r"<!--(?! CTA -->).*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if page.count("</html>") != 1 or page.count('class="' + kind + '-grid"') != 1:
        raise ValueError("Incomplete listings page.")
    if re.search(r"""<(?:link|a|nav|div|ul)\b[^>]*(?:\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?=\s|["'])|next(?=[\s/>]))|"""
                 r"""\bpagination\b|[?&](?:page|offset|start)=\d+)""", page, re.I):
        raise ValueError("Unexpected pagination. Cannot verify complete listing grids.")
    heading = ("Current Listings" if kind == "current" else
               "Recent Mortgagee Sales, Forced Sales &amp; Special Projects")
    end = '<div style="text-align:center;' if kind == "current" else "<!-- CTA -->"
    before, _, after = page.partition(f'<div class="{kind}-grid">')
    grid, boundary, _ = after.partition(end)
    if not boundary or f"<h2>{heading}</h2>" not in before:
        raise ValueError("Could not verify listing section.")
    result, skipped, destinations = [], [], set()
    remaining = grid.strip()
    while remaining.startswith("<a "):
        anchor, close, remaining = remaining.partition("</a>")
        if not close or "<a " in anchor[3:] or f'class="{kind}-card"' not in anchor:
            raise ValueError("Incomplete listing card.")
        remaining = remaining.strip()
        match = re.fullmatch(
            r'<a href="(https://(?:harcourts\.net|www\.grenadier\.co\.nz)/[a-zA-Z0-9/-]*listing/[a-zA-Z0-9-]+)" '
            rf'target="_blank" rel="noopener" class="{kind}-card">(.*)', anchor, re.S)
        if match:
            if match[1] in destinations:
                raise ValueError("Duplicate listing destination.")
            destinations.add(match[1])
        try:
            if not match or "\ufffd" in anchor:
                raise ValueError("Unrecognised listing card or link.")
            result.append(listing(kind, *match.groups(), now))
        except ValueError:
            label = re.search(rf'class="{kind}-card-address">([^<]+)', anchor)
            name = html.unescape(label[1]).strip() if label else "unknown address"
            skipped.append(f"#{len(result) + len(skipped) + 1} {name}")
    outside_cards = re.sub(r'<a\b[^>]*class="(?:current|sold)-card">.*?</a>', "", page, flags=re.S)
    if re.search(r"unavailable|unable to load|failed to load|maintenance|\berror\b", outside_cards, re.I):
        raise ValueError("Listing section unavailable.")
    if (len(result) + len(skipped) != page.count(f'class="{kind}-card"')
            or remaining.split() != ["</div>"] * (1 if kind == "current" else 2)):
        raise ValueError("Duplicate or incomplete listing section.")
    return result, skipped


def matches_card(row, phrase):
    if any(phrase in plain(row[k]) for k in ("address", "title", "badge")):
        return True
    # Keep a search for 2 Bed distinct from 12 Bed.
    return any(re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", plain(value))
               for value in [*row["details"], row.get("terms")])


def run(argv):
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("section", choices=["listed", "sold"])
        parser.add_argument("query", nargs="?", help="Address, sale terms or property details (required for sold)")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        term = args.query.strip() if args.query is not None else None
        if (term is not None and not plain(term)) or (args.section == "sold" and not term):
            raise Invalid("Supply an address or sale phrase for sold, or omit the query for listed.")
        page = fetch_text(URL, allowed_hosts={"mortgageespecialists.co.nz"}, timeout=12, max_bytes=500_000)
        meta = provenance(URL, OWNER, licence=LICENCE)
        kind = "current" if args.section == "listed" else "sold"
        rows, skipped = cards(page, kind, nztime.now())
        phrase = plain(term)
        matches = [r for r in rows if not term or matches_card(r, phrase)]
        meta.update(skipped_count=len(skipped), skipped=skipped, partial=bool(skipped))
        note = NOTE
        if skipped:
            note += f" Skipped {len(skipped)}: " + ", ".join(skipped)
            if not matches:
                raise ValueError("No verifiable match. " + note)
        if rows and not matches:
            raise Invalid("No matching cards in this section. Sale and availability unknown.")
        meta.update(section="Current Listings" if kind == "current" else "Sold selection",
                    query=term, section_total=len(rows) + len(skipped), total=len(matches), returned=len(matches),
                    paging_complete=True, page_updated=None, time_zone_assumed="Pacific/Auckland", note=note)
        if not rows:
            meta["note"] += " No properties listed in this section. Sale and availability unknown."
        return result_envelope(matches, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify listing data: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']} | {LICENCE}")
        print("{section} | {returned} of {section_total} cards".format(**meta))
        print(meta["note"])
        for row in out["results"]:
            print("{badge} | {address} | {title}".format(**row), *row["details"], sep=" | ")
            if "terms" in row:
                print(row["terms"], "(NZ time assumed, advertised time passed)" if row["event_time_passed"]
                      else "(NZ time assumed)" if row["advertised_event"] else "")
            print(row["url"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
