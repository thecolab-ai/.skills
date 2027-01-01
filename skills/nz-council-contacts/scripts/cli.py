#!/usr/bin/env python3
"""Find New Zealand council contact details as listed in the Govt.nz directory."""
import argparse
from datetime import date, datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "www.govt.nz"
BASE = "https://www.govt.nz"
DIRECTORY = BASE + "/organisations/"
OWNER = "Govt.nz (Public Service Commission)"
LICENCE = "© New Zealand Crown, Govt.nz. CC BY 4.0 with exceptions. Extracted and reformatted."
NOTICE = ("Dated directory entry only. Details may be years old. Current accuracy and missing fields "
          "unknown. Council website and contact links are listed, not checked.")
SPECIAL = {"auckland-council", "chatham-islands-council", "rotorua-lakes-council",
           "environment-canterbury", "environment-southland"}
COUNT = 78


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


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=750_000,
                                        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected source page redirect")
    return body.decode("utf-8", "replace")


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def fold(name):
    return "".join(c for c in plain(name) if c.isalnum())


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(key == "rel" and value and "next" in value.casefold().split() for key, value in attrs):
            raise ValueError("Unexpected pagination")

    def check(self, page):
        try:
            self.feed(page)
            self.close()
        except AssertionError as exc:
            raise ValueError("Malformed HTML declaration") from exc


def updated(page, *, directory=False):
    PagingGuard().check(page)
    if page.count("</html>") != 1 or (not directory and "\ufffd" in page):
        raise ValueError("Incomplete page")
    stamp, = re.findall(r'Last updated\s*<time datetime="([0-9-]+)"', page)
    if date.fromisoformat(stamp) > datetime.now(NZ).date():
        raise ValueError("Future update")
    return stamp


def councils(page):
    header, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if clean(header) != "Government A-Z":
        raise ValueError("Unexpected directory")
    entries, aliases, skipped = {}, {}, {}
    # A-Z cross-references put the alternative name before the linked council.
    links = (r'(?:<li\b[^>]*>\s*([^<]+?)\s*(?:&mdash;|—)\s*see\s+)?'
             r'<a [^>]*href="/organisations/([a-z0-9-]+)/"[^>]*>(.*?)</a>')
    for alias, slug, label in re.findall(links, page, re.S):
        if slug not in SPECIAL and not slug.endswith(("-district-council", "-regional-council", "-city-council")):
            continue
        name = clean(label)
        alias = clean(alias)
        if alias and alias not in aliases.setdefault(slug, []):
            aliases[slug].append(alias)
        if "\ufffd" in name + alias or fold(name) != fold(slug):
            skipped[slug] = f"{slug} ({name or 'unknown'})"
            continue
        entries.setdefault(slug, name)
    indexed = entries.keys() | skipped.keys()
    if len(indexed) != COUNT or not SPECIAL.issubset(indexed):
        raise ValueError("Council index changed")
    rows = [dict(council=name, url=DIRECTORY + slug + "/", aliases=aliases.get(slug, []))
            for slug, name in entries.items() if slug not in skipped]
    if not rows:
        raise ValueError("No verifiable councils")
    return rows, [(label, aliases.get(slug, [])) for slug, label in skipped.items()]


def matches_alias(term, alias):
    # Inverted Māori names in the alphabetical directory end in ", Te".
    return term == fold(alias) or (alias.endswith(", Te") and term == fold("Te " + alias[:-4]))


def contact(card):
    fields, links = card.split("</dl>")
    pairs = re.findall(r"<dt\b[^>]*>(.*?)</dt>\s*<dd\b[^>]*>(.*?)</dd>", fields, re.S)
    if not len(pairs) == fields.count("<dt") == fields.count("<dd"):
        raise ValueError("Missing card fields")
    result = {}
    for heading, value in pairs:
        key = clean(heading).removesuffix(":").lower().replace(" ", "_")
        content = clean(value)
        if not content or key in result:
            raise ValueError("Duplicate or empty contact field")
        if key in ("phone", "freephone", "fax"):
            if not re.fullmatch(r"[+()0-9 -]+", content) or len(re.sub(r"\D", "", content)) < 7:
                raise ValueError("Invalid telephone number")
        elif key == "email":
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", content):
                raise ValueError("Unexpected email address")
        elif key in ("street_address", "postal_address"):
            if 'class="street-address"' not in value:
                raise ValueError("Incomplete address")
        else:
            raise ValueError("Unexpected contact field")
        result[key] = content
    for url, kind in re.findall(r'<a href="([^"]+)"[^>]*data-type="([^"]+)"', links):
        clean_url = html.unescape(url).strip()
        parts = urlsplit(clean_url)
        if (kind not in ("website", "contactpage") or kind in result or parts.scheme not in ("https", "http")
                or not parts.hostname or parts.username is not None or not parts.hostname.endswith(".nz")):
            raise ValueError("Unexpected contact link")
        result[kind] = clean_url
    if (not {"phone", "freephone"}.intersection(result) or "website" not in result
            or not {"street_address", "postal_address"}.intersection(result)):
        raise ValueError("Incomplete contact card")
    return result


def detail(page, name):
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    sector, = re.findall(r"<h2>Sector</h2>\s*([^<]+)", page)
    cards = re.findall(r'<div class="org-contact-card">(.*?)</div>', page, re.S)
    heading = re.sub(r"\s*\([^()]+\)$", "", clean(title))
    if (fold(heading) != fold(name) or clean(sector) not in ("District Council", "Regional Council", "City Council")
            or len(cards) != 2 or page.count('class="vcard"') != 2):
        raise ValueError("Unexpected council profile")
    first, second = map(contact, cards)
    if first != second:
        raise ValueError("Contact cards disagree")
    return dict(council=name, sector=clean(sector), **first)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", nargs="?", help="unique part of a council name, omit to list all names")
    parser.add_argument("--json", action="store_true")
    url = DIRECTORY
    try:
        args = parser.parse_args(argv)
        term = fold(args.name or "")
        if args.name is not None and not term:
            raise InputError("Supply a council name")
        page = fetch(url)
        index_date = stamp = updated(page, directory=True)
        rows, damaged = councils(page)
        skipped = [" | ".join([label, *aliases]) for label, aliases in damaged]
        info = dict(indexed=len(rows), partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    directory_url=DIRECTORY, directory_updated=index_date)
        if term:
            matches = [r for r in rows if term == fold(r["council"])]
            # A damaged entry must not make an ambiguous fragment or alias look unique.
            uncertain = not matches and any(
                term in fold(label) or any(matches_alias(term, alias) for alias in aliases)
                for label, aliases in damaged)
            if not matches:
                matches = [r for r in rows if any(matches_alias(term, a) for a in r["aliases"])]
            if not matches:
                matches = [r for r in rows if term in fold(r["council"])]
            if skipped and (uncertain or not matches):
                meta = provenance(url, OWNER, latest_data=stamp, licence=LICENCE)
                meta.update(info)
                return error_envelope(6, "Cannot verify a unique match in the partial directory.", meta)
            if not matches:
                raise InputError("No matching council. Omit the name to list the directory.")
            if len(matches) > 1:
                raise InputError("Specify one council from " + ", ".join(r["council"] for r in matches))
            url = matches[0]["url"]
            profile = fetch(url)
            stamp = updated(profile)
            rows = [dict(detail(profile, matches[0]["council"]), aliases=matches[0]["aliases"])]
        meta = provenance(url, OWNER, latest_data=stamp, licence=LICENCE)
        meta.update(info, total=len(rows), paging_complete=True, warning=NOTICE, timezone="Pacific/Auckland")
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}. Try a New Zealand home connection.",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Govt.nz listing ({exc}). Contacts unknown.", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["licence"])
        status = "partial index" if meta["partial"] else "full index"
        print(f"Page updated {meta['latest_data']} (NZ) · {meta['total']} of {meta['indexed']} councils · {status}")
        print(NOTICE)
        for row in data["results"]:
            if "url" in row:
                print(row["council"], row["url"], " | ".join(row["aliases"]))
            else:
                for key, value in row.items():
                    if value:
                        print(key.replace("_", " ").capitalize(), " | ".join(value) if key == "aliases" else value)
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']}")
    if "--json" not in argv and data["meta"].get("partial"):
        print("Skipped", data["meta"]["skipped_count"], *data["meta"]["skipped"], file=sys.stderr)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
