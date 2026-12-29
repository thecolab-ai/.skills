#!/usr/bin/env python3
"""Search the Home Affairs combined skilled occupation table."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://immi.homeaffairs.gov.au/visas/working-in-australia/skill-occupation-list"
HOST = "immi.homeaffairs.gov.au"
OWNER = "Australian Government Department of Home Affairs"
LICENCE = "CC BY 3.0 Australia for covered material"
LAW_PATH = "/what-we-do/skilled-migration-program/visa-options/legislative-instruments"
WARNING = ("Page edit date only. Entries may be historical. Visa labels as printed. Caveat details omitted. "
           "Current legal effect and eligibility unknown. Home Affairs points to legislative instruments.")
LISTS = {"ROL", "RSMS ROL", "MLTSSL", "STSOL", "CSOL"}
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s>]))""", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())



class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def search_key(value, literal=False):
    value = plain(value)
    if literal:
        return re.sub(r"\s*([()])\s*", r"\1", value)
    return " ".join(re.sub(r"[()]", " ", value).split())


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).replace("\u200b", "").split())


def visa_entries(row):
    """Cross-check the filter labels with the displayed list, excluding nested caveat text."""
    labels, markup = row.get("visas"), row.get("visacaveats")
    if not isinstance(labels, str) or not isinstance(markup, str):
        return None
    expected = [clean(label) for label in labels.split(";") if label.strip()]
    if not markup.startswith("<div>"):
        return None
    try:
        root = ET.fromstring(markup.replace("<br>", "<br/>"))
    except ET.ParseError:
        return None
    if (len(root) != 1 or root[0].tag != "ul" or root[0].get("class") != "table-search-skill"
            or len(root[0]) != len(expected) or (root[0].text or "").strip()):
        return None
    entries = []
    for item, label in zip(root[0], expected):
        if (item.tag != "li" or (item.tail or "").strip() or not re.match(r"[0-9]{3} - .", label)
                or clean(item.text or "") != label):
            return None
        marked = len(item) > 0
        if marked and ([node.tag for node in item] != ["br", "span", "div"]
                       or item[1].get("class") != "table-search-caveat-link"
                       or item[1].findtext("a") != "caveats apply"):
            return None
        entries.append(dict(printed=label, caveat_marked=marked))
    return entries


def occupation(row):
    title = clean(row["occupation"])
    lists = row["list"].split(";")
    if not title or not set(lists) <= LISTS or len(set(lists)) != len(lists):
        raise ValueError("Missing occupation or unexpected list labels")

    raw = row["anzscocode"]
    labels = [clean(s) for s in re.findall(r"<a\b[^>]*>(.*?)</a>", raw, re.S)]
    if not labels or clean(raw) != " ".join(labels):
        raise ValueError("Incomplete ANZSCO entries")
    codes, editions, warnings = [], set(), []
    for label in labels:
        match = re.fullmatch(r"ANZSCO (20[0-9]{2}) [-–] (?:(?:Subclass 186 and 482(?: visas?)?|all other visas) - )?([0-9]{6})", label)
        if not match:
            raise ValueError("Unexpected ANZSCO label")
        edition, code = match.groups()
        if edition in editions:
            warnings.append(f"Multiple entries labelled ANZSCO {edition}. Edition mapping uncertain")
        editions.add(edition)
        codes.append(dict(edition=edition, code=code, printed=label))

    # Each visible authority link is followed by a hidden panel with other links.
    markup = row.get("assessauth")
    body = ""
    if markup is not None and markup.strip():
        (body,) = re.findall(r"^<div><ul class='table-search-skill'>(.*)</ul></div>$", markup.strip(), re.S)
    authorities, names = [], {}
    for item in re.findall(r"<li>(.*?)</li>", body, re.S):
        link = re.match(r"<a\b[^>]*>([^<]+)</a>", item)
        if not link or not clean(link[1]):
            raise ValueError("Missing authority label")
        authorities.append(clean(link[1]))
        headings = re.findall(r"<span class='clickbot-skill-sub-heading'>([^<]+)</span>", item)
        if len(headings) == 1 and clean(headings[0]):
            names[authorities[-1]] = clean(headings[0])
    if (len(authorities) != body.count("<li") or len(authorities) != body.count("</li>")
            or re.sub(r"<li>.*?</li>", "", body, flags=re.S).strip()):
        raise ValueError("Unrecognised assessing authority markup")
    if not authorities:
        warnings.append("No assessing authority displayed. Authority unknown")
    visas = visa_entries(row)
    if visas is None:
        warnings.append("Visa entries could not be verified")
    return dict(occupation=title, anzsco=codes, occupation_lists=lists,
                assessing_authorities=authorities or None, authority_names=names,
                visa_entries=visas, warnings=warnings)


def parse(page, today):
    page = visible_html(page)
    if ("</html>" not in page or "\ufffd" in page or NEXT_LINK.search(page)
            or f'href="{LAW_PATH}"' not in page):
        raise ValueError("Incomplete or changed skilled occupation page")
    stamp, = re.findall(r'<span id="pageModified"[^>]*>(\d{1,2}/\d{1,2}/\d{4}) [^<]+</span>', page)
    edited = datetime.strptime(stamp, "%d/%m/%Y").date()
    if edited > today:
        raise ValueError("Future page edit date")
    encoded, = re.findall(r'<input [^>]*id="[^"]+_PageJSONDataHiddenField_Input" value="([^"]+)"\s*/>', page)
    raw = json.loads(html.unescape(encoded))
    if not isinstance(raw, list) or not raw:
        raise ValueError("Missing occupation table")
    rows, skipped = [], []
    for index, row in enumerate(raw, 1):
        try:
            rows.append(occupation(row))
        except (ValueError, KeyError, TypeError, AttributeError):
            title = row.get("occupation") if isinstance(row, dict) else None
            skipped.append(f"row {index} " + (clean(title) if isinstance(title, str) else "unknown occupation"))
    if not rows:
        raise ValueError("No verifiable occupations")
    if len({r["occupation"].casefold() for r in rows}) != len(rows):
        raise ValueError("Duplicated occupation title")
    return edited.isoformat(), rows, skipped


def lookup(args):
    # Keep literal substring searches such as "(General)" when explicitly requested.
    title = search_key(args.occupation or "", literal=True)
    literal = "(" in title or ")" in title
    if args.occupation is not None and title in ("", "()"):
        raise InputError("Supply an occupation name")
    if args.code is not None and not re.fullmatch("[0-9]{6}", args.code):
        raise InputError("Supply six ANZSCO digits")
    body, _, final = nzfetch.fetch_bytes(
        URL, allowed_hosts={HOST}, timeout=18, max_bytes=6_000_000, expect_json=False)
    expected, actual = urlsplit(URL), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the source page")
    page = body.decode("utf-8")
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    edited, rows, skipped = parse(page, today)
    matches = [r for r in rows if title in search_key(r["occupation"], literal) and
               (not args.code or any(c["code"] == args.code for c in r["anzsco"]))]
    warning = f" Skipped unreadable occupations ({len(skipped)}): " + ", ".join(skipped) if skipped else ""
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=edited)
    meta.update(total_rows=len(rows) + len(skipped), returned=len(matches), paging_complete=True, warning=WARNING + warning,
                legislative_instruments=f"https://{HOST}{LAW_PATH}")
    if skipped:
        meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        if not matches:
            return error_envelope(6, "Skipped rows could match the requested occupation." + warning, meta)
    if not matches:
        return error_envelope(2, "No verified match in the published table. Eligibility unknown.", meta)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--occupation", help="part of an occupation title")
    parser.add_argument("--code", help="exact six-digit ANZSCO code in any displayed edition")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, AttributeError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify skilled occupation table: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | updated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total_rows']} rows on one page. {meta['warning']}")
        print(meta["legislative_instruments"])
        for row in data["results"]:
            print(row["occupation"], "|", ", ".join(row["occupation_lists"]))
            for entry in row["anzsco"]:
                print(" ", entry["printed"])
            print("  Assessing authorities", ", ".join(row["assessing_authorities"] or ["unknown"]))
            for label, name in row["authority_names"].items():
                print(" ", label, "|", name)
            for visa in row["visa_entries"] or []:
                print(" ", visa["printed"] + (" | caveats apply" if visa["caveat_marked"] else ""))
            for warning in row["warnings"]:
                print(" ", warning)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
