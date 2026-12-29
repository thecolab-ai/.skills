#!/usr/bin/env python3
"""Read Far North District Council's published water outage lists."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.fndc.govt.nz"
URL = "https://" + HOST + "/Services/Water/Water-outage-updates"
OWNER = "Far North District Council"
SECTIONS = ("unplanned", "planned", "resolved")
EMPTY = {
    "unplanned": "No unplanned water outages were found, please check again later.",
    "planned": "There are currently no planned outages. Please check with your service provider.",
}
NOTE = ("Council text lists only. Times as printed in Pacific/Auckland. Missing years and list update time "
        "unknown. Page edit can predate entries. Notices may be stale or incomplete. Current water service, "
        "safety and address coverage unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def fold(s):
    return plain(s)


STREETS = {"rd": "road", "st": "street", "dr": "drive", "ave": "avenue", "pl": "place",
           "ln": "lane", "cres": "crescent", "tce": "terrace"}


def street_text(text):
    words = text.replace("&", " and ").replace(",", " ").replace(".", " ").split()
    return " ".join(STREETS.get(w, w) for w in words)


def matches(term, text):
    wording = fold(text)
    expanded = street_text(term)
    return term in wording or bool(expanded and expanded in street_text(wording))


def require(condition):
    if not condition:
        raise ValueError("Unexpected or incomplete outage lists")


def read_section(section, block, skipped):
    require(block.count("<ul") == block.count("</ul>") == 1 and not re.search(
        r"<(?:img|script|iframe|style|a)\b|\bhidden\b|display\s*:\s*none", block, re.I))
    before, items, after = re.split(r"<ul\b[^>]*>(.*?)</ul>", block, flags=re.S)
    require(not clean(before))
    if not items.strip():
        if section == "resolved" and re.fullmatch(r"\s*</div>\s*<hr />\s*", after):
            return []
        require(section in EMPTY and clean(after) == EMPTY[section] and after.count("<p ") == 1)
        return [dict(section=section, kind="empty_statement", text=clean(after))]
    require(not clean(after))
    parts = re.findall(r"<li\b[^>]*>(.*?)</li>", items, re.S)
    require(parts and len(parts) == block.count("<li") == block.count("</li>")
            and clean(items) == clean(" ".join(parts)))
    results = []
    for index, part in enumerate(parts, 1):
        wording = re.sub(r" +([.,])", r"\1", clean(part))
        row = dict(section=section, kind="notice", text=wording)
        valid = (re.search(r"\b(?:[1-9]|[12]\d|3[01]) (?:January|February|March|April|May|June|July|"
                           r"August|September|October|November|December)\b", wording)
                 and part.count("<b>") == part.count("</b>") and "\ufffd" not in wording)
        if section == "resolved":
            place = re.search(r"restored to\s*<b>([^<]+)</b>", part)
            before, phrase, _ = wording.partition("water has been restored to")
            clock = r"\b\d{1,2}:\d\d [ap]m\b"
            valid = valid and phrase and place and clean(place[1]) and re.search(clock, wording)
            if valid:
                when = before.rstrip(" -–—")
                if not re.search(clock, when):
                    after = clean(part[place.end():]).strip(" .,-–—")
                    when = after.removeprefix("at ") if re.search(clock, after) else None
                row.update(restored_at_text=when, location=clean(place[1]))
        if valid:
            results.append(row)
        else:
            skipped.append(f"{section} notice {index} ({wording[:160]})")
    return results


def parse(page, now):
    require(page.count("</html>") == 1 and not re.search(
        r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)|\bclass\s*=\s*["'][^"'<>]*pagin""", page, re.I))
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    edited = datetime.fromisoformat(stamp)
    require(edited.tzinfo and edited <= now)
    body = re.sub(r"<!--.*?-->", "", page[page.rfind("<h1"):], flags=re.S)
    require(clean(body.split("</h1>")[0]) == "Water outage updates")
    content, = re.findall(r"<h3>Unplanned water outages</h3>(.*?)<h3>Questions and answers</h3>", body, re.S)
    unplanned, rest = content.split("<h3>Planned water outages</h3>")
    planned, resolved = rest.split("<h3>Resolved water outages</h3>")
    records, skipped = [], []
    blank_resolved = False
    for section, block in zip(SECTIONS, (unplanned, planned, resolved), strict=True):
        require("<h3" not in block)
        previous = len(skipped)
        entries = read_section(section, block, skipped)
        if section == "resolved":
            blank_resolved = not entries and len(skipped) == previous
        records.extend(entries)
    return stamp, records, skipped, blank_resolved


def fetch_text(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_500_000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return data.decode("utf-8-sig")


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", choices=SECTIONS)
    parser.add_argument("--find", type=fold, help="substring of the notice text")
    parser.add_argument("--json", action="store_true")
    try:
        options = parser.parse_args(args)
        if options.find == "":
            parser.error("Use a nonblank search term")
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    try:
        page = fetch_text(URL)
        stamp, rows, skipped, blank_resolved = parse(page, datetime.now(NZ))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify council water outage lists. Service unknown.", provenance(URL, OWNER))
    selected = [r for r in rows if (not options.section or options.section == r["section"])
                and (not options.find or (r["kind"] == "notice" and matches(options.find, r["text"])))]
    blank = blank_resolved and options.section in (None, "resolved")
    meta = provenance(URL, OWNER, latest_data=stamp, licence="© Far North District Council. Reuse permission unknown.")
    meta.update(date_basis="Page edit only", warning=NOTE, paging_complete=True, total=len(rows),
                returned=len(selected), listed_notices=sum(r["kind"] == "notice" for r in rows),
                partial=blank or bool(skipped))
    if blank:
        meta["warning"] += " Blank resolved list. Counts cover planned and unplanned entries only."
    if skipped:
        meta.update(skipped=len(skipped), skipped_records=skipped)
        warning = f"Skipped {len(skipped)} invalid records: {', '.join(skipped)}."
        meta["warning"] += " " + warning
        if not selected or (not meta["listed_notices"] and not options.section):
            return error_envelope(6, warning + " Cannot verify notices. Service unknown.", meta)
    if not selected:
        if blank:
            return error_envelope(6, "No verified match. Resolved history and service unknown.", meta)
        return error_envelope(2, "No listed notice matches. Service unknown. Omit filters to list all.", meta)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, "· page edit", meta["latest_data"])
        print(meta["warning"])
        print(f"{meta['returned']}/{meta['total']} entries including empty statements · "
              f"{meta['listed_notices']} notices on page")
        for r in data["results"]:
            print(r["section"], r["text"], sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
