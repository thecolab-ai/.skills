#!/usr/bin/env python3
"""Research providers and certifiers Inland Revenue has approved for the R&D tax incentive (RDTI)."""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
import urllib.parse
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

BASE = ("https://www.ird.govt.nz/research-and-development/tax-incentive/contractors-certifiers-approved-research-"
        "providers-and-rdti-credit-recipients/")
PROVIDERS_URL = BASE + "approved-research-providers/list"
CERTIFIERS_URL = BASE + "certifiers/approved-certifiers-list"
PUBLISHER = "Inland Revenue"
LICENCE = "Crown copyright, CC BY 4.0"
STALE_DAYS = 365
FEWEST_PROVIDERS = 50  # 191 in December 2026. Far fewer means the page no longer holds the whole list.

PROVIDERS_NOTE = ("Research areas are free text in IRD's words, usually one short line, so a provider may do more than it says. "
                  "IRD gives no approval dates or locations for providers.")
CERTIFIERS_NOTE = "Dates are the ones shown on the page, in New Zealand time. A ceased certifier stays on the list."
# IRD writes both, so a search for one also looks for the other. The output says so.
SAME_AREA = {"ai": "artificial intelligence", "artificial intelligence": "ai"}


class InputError(ValueError):
    """An argument problem that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


# --- reading a page -----------------------------------------------------------------------

def text(node, skip=()) -> str:
    def parts(item):
        if isinstance(item, str):
            yield item
        elif item.tag not in skip:
            for child in item.children:
                yield from parts(child)
    joined = re.sub("[\u200b\u200c\u200d\u2060\ufeff]", "", "".join(parts(node)))
    return " ".join(joined.split())


def nodes(node, *tags: str) -> list:
    return [one for one in node.walk() if one.tag in tags]


def day(value: str) -> str | None:
    for style in ("%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(value.strip(), style).date().isoformat()
        except ValueError:
            continue
    return None


def read_page(markup: str) -> tuple[str, list]:
    """IRD's last updated date, and each entry as (heading, the elements below it)."""
    page = empty_page.read(markup)
    main, updates = page.find("#main-content"), page.find(".ir-latest-date-value")
    if not page.ended or len(main) != 1 or len(updates) != 1:
        raise ValueError("IRD page is cut off or its layout has changed")
    updated = day(text(updates[0]))
    if not updated:
        raise ValueError(f"Unreadable IRD last updated date: {text(updates[0])!r}")
    entries: list[tuple[str, list]] = []
    for box in main[0].walk():
        if "accordion-content" not in box.classes():
            continue
        below = None
        for child in box.children:
            if isinstance(child, str):
                continue
            if child.tag == "h3":
                below = []
                entries.append((text(child), below))
            elif text(child):
                if below is None:  # something is listed above the first name
                    below = []
                    entries.append(("", below))
                below.append(child)
    # A bare heading with nothing under it is a leftover in IRD's editor, not an entry.
    entries = [(name, below) for name, below in entries if name or below]
    if not entries or sum(one.tag == "h3" and bool(text(one)) for one in main[0].walk()) != sum(bool(n) for n, _ in entries):
        raise ValueError("Entries not found where expected on the IRD page. Its layout has changed")
    return updated, entries


def websites(below: list) -> list[str]:
    """Web addresses that are shown. Email links, editor leftovers and malformed addresses are left out."""
    found = []
    for link in (one for block in below for one in nodes(block, "a")):
        href, shown = link.get("href").strip(), text(link)
        if not shown:
            continue
        parsed = urllib.parse.urlsplit(href) if re.fullmatch(r"https?://[^\s@]+", href, re.I) else None
        if parsed and "." in parsed.netloc:
            address = href
        elif re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/[^\s@]*)?", shown, re.I) and "email-protection" not in href:
            address = shown  # the link is broken but the page shows the address
        else:
            continue
        if address not in found:
            found.append(address)
    return found


CONTACT = re.compile(r"\S*@\S*|(?:\+?\d[\s()-]*){7,}")


def looks_personal(value: str) -> bool:
    return bool(CONTACT.search(value)) or "email" in value.lower()


def parse_providers(markup: str) -> dict:
    updated, entries = read_page(markup)
    rows, skipped = [], []
    for name, below in entries:
        area = None
        for block in below:
            words = text(block, skip=("a",))
            label = re.match(r"main research(?: areas?)?\s*[-:\u2013\u2014]?\s*(.*)", words, re.I)
            if label:
                area = " ".join(CONTACT.sub("", label[1]).split()) or None
                break
            # A few entries leave the label out. A line holding a link is a contact line.
            if area is None and words and not nodes(block, "a") and not looks_personal(words):
                area = words
        if not name:
            skipped.append("an entry without a name")
            continue
        rows.append({"name": name, "research_area": area, "websites": websites(below), "source_url": PROVIDERS_URL})
    if len(rows) < FEWEST_PROVIDERS:
        raise ValueError(f"Only {len(rows)} providers on the IRD page, far fewer than expected. Its layout may have changed")
    return {"updated": updated, "rows": rows, "skipped": skipped}


def parse_certifiers(markup: str) -> dict:
    updated, entries = read_page(markup)
    rows, skipped = [], []
    for name, below in entries:
        said = {}
        for block in below:
            found = re.match(r"(trade name|approval date|cease date|status)\s*:\s*(.*)", text(block, skip=("a",)), re.I)
            if found:
                said[found[1].lower()] = found[2].strip()
        dates = {key: day(said[key]) if key in said else None for key in ("approval date", "cease date")}
        unread = [key for key in dates if key in said and not dates[key]]
        if not name or not said.get("status") or unread:
            skipped.append(f"{name or 'an entry without a name'} ({unread[0] if unread else 'status'} not readable)")
            continue
        trade = said.get("trade name") or None
        rows.append({"name": name, "trade_name": name if trade and trade.lower() == "same as registered name" else trade,
                     "certifier_status": said["status"], "approved_on": dates["approval date"],
                     "ceased_on": dates["cease date"], "websites": websites(below), "source_url": CERTIFIERS_URL})
    if not rows:
        raise ValueError("No readable certifiers on the IRD page. Its layout has changed")
    return {"updated": updated, "rows": rows, "skipped": skipped}


# --- matching -----------------------------------------------------------------------------

def key(value: str) -> str:
    """For matching: no case, macrons or punctuation, '&' as 'and', 'Ltd' as 'limited'."""
    plain = "".join(one for one in unicodedata.normalize("NFKD", value) if not unicodedata.combining(one)).casefold()
    words = re.sub(r"[^\w\s]", " ", re.sub(r"['\u2018\u2019.]", "", plain).replace("&", " and ")).split()
    return " ".join("limited" if word == "ltd" else word for word in words)


def name_matches(asked: str, *names: str | None) -> bool:
    """The asked words, in order, from the start of a word. Spacing is ignored: 'aces forge' finds AcesForge."""
    solid = asked.replace(" ", "")
    for have in (key(name) for name in names if name):
        if f" {asked}" in f" {have}":
            return True
        joined = ""
        for word in have.split() if len(solid) >= 4 else ():
            if have.replace(" ", "").startswith(solid, len(joined)):
                return True
            joined += word
    return False


SMALL = {"and", "of", "the", "in", "limited"}


def plain_words(value: str) -> list[str]:
    """A key() without its small words, and with one spelling for New Zealand, company and incorporated."""
    same = {"company": "co", "incorporated": "inc"}
    return [same.get(word, word) for word in value.replace("new zealand", "nz").split() if word not in SMALL]


def loosely(asked: str, name: str) -> bool:
    """All the asked words in any order, or the start of the name when only a closing 'NZ' was added to it."""
    want, have = plain_words(asked), plain_words(key(name))
    if not want:
        return False
    return set(want) <= set(have) or (len(want) > 1 and want[-1] == "nz" and have[:len(want) - 1] == want[:-1])


def site_label(address: str) -> str:
    """The site's own name: 'ey' for www.ey.com."""
    host = urllib.parse.urlsplit(address if "//" in address else "//" + address).netloc.lower()
    return re.sub(r"^www\d*\.", "", host).split(".")[0].replace("-", "")


def find_name(asked: str, rows: list, warnings: list, meta: dict) -> list:
    """By name, else by its words in any order, else by web address (EY is listed as Ernst & Young), else nothing but the similar names there are."""
    found = [row for row in rows if name_matches(asked, row["name"], row.get("trade_name"))]
    if found:
        return found
    found = [row for row in rows if any(loosely(asked, name) for name in (row["name"], row.get("trade_name")) if name)]
    if found:
        warnings.append("Not listed the way it was asked. Matched on the words in any order instead, so check it is the "
                        "right organisation")
        return found
    asked = re.sub(r"(?<=\w) (?:nz|new zealand)$", "", asked)  # 'EY New Zealand' is still ey.com
    found = [row for row in rows if asked.replace(" ", "") in [site_label(one) for one in row["websites"]]]
    if found:
        warnings.append("No listed name matches. Matched by web address instead, so check it is the right organisation")
        return found
    size, similar = len(asked.split()), []
    for row in rows:
        words = key(row["name"]).split()
        parts = [" ".join(words[at:at + size]) for at in range(max(1, len(words) - size + 1))]
        if any(difflib.SequenceMatcher(None, asked, part).ratio() >= 0.8 for part in parts):
            similar.append(row["name"])
    if similar:
        meta["similar_names"] = similar
        warnings.append(f"No match, but the list has similar names: {'; '.join(similar)}")
    return []


def area_matches(asked: str, area: str) -> bool:
    """Every asked word starts a word of the area. Words of up to three letters must match whole, so AI is not 'air'."""
    have = key(area).split()
    return all(any(one == word or (len(word) > 3 and one.startswith(word)) for one in have) for word in asked.split())


# --- commands -----------------------------------------------------------------------------

def run(args) -> tuple[dict, list]:
    asked = None
    if args.name is not None:
        asked = re.sub(r"(?<=\w) limited$", "", key(args.name))
        if len(asked.replace(" ", "")) < 2:
            raise InputError("--name needs at least two letters or digits")
    areas: list[str] = []
    if args.command == "providers":
        if args.limit < 1 or args.offset < 0:
            raise InputError("--limit must be 1 or more and --offset 0 or more")
        for given in args.area or []:
            if len(key(given).replace(" ", "")) < 2:
                raise InputError("--area needs at least two letters")
            areas += [one for one in (key(given), SAME_AREA.get(key(given))) if one and one not in areas]
        url, parse = PROVIDERS_URL, parse_providers
    else:
        url, parse = CERTIFIERS_URL, parse_certifiers
    markup = nzfetch.fetch_text(url, timeout=10, max_bytes=3_000_000, allowed_hosts={"www.ird.govt.nz"}, same_page=True)
    data = parse(markup)
    rows = data["rows"]
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=data["updated"])
    meta.update(timezone="Pacific/Auckland", published=len(rows) + len(data["skipped"]))
    warnings = []
    if data["skipped"]:
        meta["skipped"] = data["skipped"]
        warnings.append(f"{len(data['skipped'])} entries could not be read: {'; '.join(data['skipped'])}")
    if args.command == "providers":
        meta["note"] = PROVIDERS_NOTE
        if asked:
            rows = find_name(asked, rows, warnings, meta)
        if areas:
            meta["area_terms"] = areas
            blank = [row["name"] for row in rows if not row["research_area"]]
            broad = [row["name"] for row in rows if row["research_area"] and area_matches("broad", row["research_area"])]
            rows = [row for row in rows if row["research_area"] and any(area_matches(one, row["research_area"]) for one in areas)]
            kept = {row["name"] for row in rows}
            broad = [name for name in broad if name not in kept]
            if broad:
                meta["broad_providers_not_matched"] = broad
                warnings.append(f"{len(broad)} other providers are listed with a broad capability, not a field, so an area "
                                "search cannot place them: " + "; ".join(broad))
            if blank:
                meta["no_area_listed"] = blank
                warnings.append(f"No research area is given for: {'; '.join(blank)}")
        page = rows[args.offset:args.offset + args.limit]
        if rows and not page:
            raise InputError(f"--offset {args.offset} is past the last of {len(rows)} entries")
    else:
        meta["note"] = CERTIFIERS_NOTE
        if asked:
            rows = find_name(asked, rows, warnings, meta)
        if args.status:
            unknown = [f"{row['name']} ({row['certifier_status']})" for row in rows
                       if row["certifier_status"].lower() not in ("approved", "ceased")]
            if unknown:
                warnings.append(f"Left out, since IRD uses a new status for them: {'; '.join(unknown)}")
                data["skipped"] = meta["skipped"] = data["skipped"] + unknown
            rows = [row for row in rows if row["certifier_status"].lower() == args.status]
        page = rows
    age = (datetime.now(NZ).date() - datetime.fromisoformat(data["updated"]).date()).days
    if age > STALE_DAYS:
        warnings.append(f"IRD last updated this page {age} days ago, on {data['updated']}. Later changes would not show")
    meta.update(matched=len(rows), returned=len(page), partial=bool(data["skipped"]))
    if args.command == "providers":
        meta["offset"] = args.offset
        if args.offset + len(page) < len(rows):
            meta["next_offset"] = args.offset + len(page)
    if warnings:
        meta["warnings"] = warnings
    return meta, page


def show(args, meta: dict, rows: list) -> None:
    for row in rows:
        if args.command == "providers":
            print(f"{row['name']}: {row['research_area'] or '(no research area given)'}")
        else:
            print(f"{row['name']}: {row['certifier_status']}")
            if row["trade_name"] and row["trade_name"] != row["name"]:
                print(f"  Trades as {row['trade_name']}")
            print(f"  Approved {row['approved_on'] or '(no date given)'}"
                  + (f", ceased {row['ceased_on']}" if row["ceased_on"] else ""))
        for site in row["websites"]:
            print(f"  {site}")
    if not rows:
        print("Nothing on IRD's list matches.")
    print(f"\n{meta['returned']} of {meta['matched']} matching entries, {meta['published']} on the list.")
    if "area_terms" in meta:
        print(f"Areas searched for: {', '.join(meta['area_terms'])}")
    if "next_offset" in meta:
        print(f"More: add --offset {meta['next_offset']}")
    print(meta["note"])
    for line in meta.get("warnings", []):
        print(f"Note: {line}")
    print(f"{PUBLISHER} ({LICENCE}) {meta['source_url']}")
    print(f"Page last updated {meta['latest_data']} (NZ date), retrieved {meta['retrieved_at']}")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="IRD's approved research providers and certifiers for the RDTI", allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    providers = sub.add_parser("providers", help="approved research providers", allow_abbrev=False)
    providers.add_argument("--name", help="provider name, or the start of any word in it")
    providers.add_argument("--area", action="append", help="words in the research area. Repeat it to accept any of several")
    providers.add_argument("--limit", type=int, default=50)
    providers.add_argument("--offset", type=int, default=0)
    certifiers = sub.add_parser("certifiers", help="R&D certifiers with their approval status", allow_abbrev=False)
    certifiers.add_argument("--name", help="registered or trade name, or the start of any word in it")
    certifiers.add_argument("--status", choices=("approved", "ceased"))
    for command in (providers, certifiers):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    meta = provenance(CERTIFIERS_URL if "certifiers" in argv[:1] else PROVIDERS_URL, PUBLISHER, licence=LICENCE)
    try:
        args = build_parser().parse_args(argv)
        meta, rows = run(args)
    except InputError as exc:
        failure = error_envelope(2, str(exc), meta)
    except nzfetch.Blocked as exc:
        failure = error_envelope(4, f"network error: blocked: {exc}", meta, retry_after=exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        failure = error_envelope(6, f"IRD page has moved or changed: {exc}", meta, retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        failure = error_envelope(5, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        failure = error_envelope(6, str(exc), meta)
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False))
        else:
            show(args, meta, rows)
        return 0
    if "--json" in argv:
        print(json.dumps(failure, indent=2, ensure_ascii=False))
    else:
        print(f"nz-rdti-research-providers: {failure['error']['message']}", file=sys.stderr)
    return failure["error"]["code"]


if __name__ == "__main__":
    raise SystemExit(main())
