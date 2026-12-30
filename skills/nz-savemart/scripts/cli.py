#!/usr/bin/env python3
"""Read SaveMart NZ branch hours, with optional branch or street text."""
import argparse
import unicodedata
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.savemart.co.nz"
BASE = "https://" + HOST + "/locations"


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


def normal(text):
    return "".join(c for c in plain(text) if c.isalnum())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def expanded(text):
    words = {"mt": "mount", "rd": "road", "st": "street", "ave": "avenue", "cres": "crescent"}
    return normal(re.sub(r"\b(?:mt|rd|st|ave|cres)\b", lambda m: words[m[0]], plain(text)))


def schedule(card):
    block, = re.findall(r'<div class="wysiwyg">(.*?)</div>', card, re.S)
    if "<div" in block or "\ufffd" in card:
        raise ValueError("incomplete branch")
    lines = [text for part in re.split(r"</p>|<br\s*/?>", block) if (text := clean(part))]
    if not lines or not re.search(r"\d\s*(?:am|pm)|closed", " ".join(lines), re.I):
        raise ValueError("missing trading hours")
    days = re.findall(r'<span class="days">(.*?)</span>', card, re.S)
    return lines, clean(days[0]) if len(days) == 1 else None


def parse(page, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    marker = '<div class="location-card">'
    cards = page.split(marker)[1:]
    if (not cards or "</html>" not in page or "All Regions" not in page
            or re.search(r"rel\s*=\s*['\"]?next\b", page, re.I) or page.count('class="location"') > len(cards)
            or page.count('class="h4 address"') > len(cards)):
        raise ValueError("unverified or paged branch directory")
    rows, addresses, names = [], [], []
    for i, card in enumerate(cards, 1):
        title = ""
        try:
            name, = re.findall(r'<span class="location">(.*?)</span>', card, re.S)
            title = clean(name)
            names.append(normal(title))
            address, = re.findall(r'<span class="h4 address">(.*?)</span>', card, re.S)
            address = clean(address)
            if not normal(title) or not normal(address):
                raise ValueError("incomplete branch")
            # A missing schedule does not resolve a published address conflict.
            addresses.append((title, normal(address), expanded(address)))
            hours, days = schedule(card)
            rows.append((i, dict(branch=title, listed_address=address, hours_text=hours, days_text=days)))
        except ValueError:
            skipped.append(f"card {i} ({title or 'unnamed'})")
    verified = []
    for i, row in rows:
        if names.count(normal(row["branch"])) > 1:
            skipped.append(f"card {i} ({row['branch']})")
            continue
        address = row["listed_address"]
        literal, full = normal(address), expanded(address)
        other = list(dict.fromkeys(name for name, short, long in addresses
                                   if name != row["branch"] and (short == literal or long == full)))
        row["also_listed_for"] = other
        row["warning"] = ("Address uncertain. Also listed for " + ", ".join(other)) if other else None
        verified.append(row)
    if not verified:
        raise ValueError("no verifiable branch cards")
    return verified


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("text", nargs="?", help="part of branch or street, all branches if omitted")
    parser.add_argument("--json", action="store_true")

    skipped = []

    def meta():
        return dict(provenance(BASE, "SaveMart", licence="Copyright SaveMart. No open licence identified."),
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))

    try:
        args = parser.parse_args(argv)
        query = normal(args.text or "")
        if args.text is not None and not query:
            raise InputError("Supply branch or street text")
        raw, _, final = nzfetch.fetch_bytes(BASE, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000)
        if final.removesuffix("/") != BASE.removesuffix("/"):
            raise ValueError("Redirect changed the requested page")
        page = raw.decode("utf-8")
        rows = parse(page, skipped)
        term = expanded(args.text)
        matches = [r for r in rows if any(query in normal(value) or term in expanded(value)
                                          for value in (r["branch"], r["listed_address"]))]
        if not matches:
            if skipped:
                raise ValueError("Cannot establish a match in an incomplete directory")
            raise InputError("No matching SaveMart branch or street")
        info = dict(meta(), total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    updated_at=None, timezone="Pacific/Auckland",
                    note="Undated local hours (Pacific/Auckland). Headline day counts may conflict with "
                         "the schedule. Holiday changes may be missing. No open-now status.")
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify SaveMart directory ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    if data["meta"]["partial"]:
        print("Partial. Skipped", data["meta"]["skipped_count"], *data["meta"]["skipped"], file=sys.stderr)
    if "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["returned"], "of", info["total"], "•", info["note"])
        for row in data["results"]:
            print(row["branch"], "•", row["listed_address"])
            if row["days_text"]:
                print("  Headline", row["days_text"])
            if row["warning"]:
                print(" ", row["warning"])
            for line in row["hours_text"]:
                print(" ", line)
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
