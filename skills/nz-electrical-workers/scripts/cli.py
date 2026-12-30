#!/usr/bin/env python3
"""Check an electrical worker's public EWRB register listing."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Electrical Workers Registration Board"
HOST = "kete.mbie.govt.nz"
ROOT = "https://" + HOST
SEARCH = ROOT + "/EW/EWPRSearch/AEWPRSearch/"
PROFILE = r"/EW/EWPRSearch/practitioner/\?id=[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
NOTICE = ("Only for finding or checking an electrical worker. Includes practitioners not currently licensed. "
          "Licensed? describes the worker. Check individual classes and identity on the register. "
          "Source total and register update date unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def read_source(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=60, max_bytes=4_000_000)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.netloc != HOST
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(received.query, keep_blank_values=True, errors="strict")
            != parse_qs(requested.query, keep_blank_values=True, errors="strict")):
        raise ValueError("Redirect changed the requested page or search")
    return data.decode("utf-8-sig")


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Unexpected electrical register page structure")
    return matches[0]


def plain(text):
    text = html.unescape(text)
    if "<" in text or "\ufffd" in text:
        raise ValueError("Unexpected register field markup")
    return " ".join(text.split())


def normalise(value):
    # Keep macrons in exact register searches. Only standardise typography.
    value = unicodedata.normalize("NFC", value)
    value = re.sub("[‘’ʼʻ]", "'", value)
    return re.sub(r"\s*[-‐‑‒–—―−]\s*", "-", " ".join(value.split()))


def number_term(value):
    match = re.fullmatch(r"([a-zA-Z]+)[ -]?([0-9]+)", normalise(value))
    if not match:
        raise InputError("Supply the registration class letters and digits")
    return match[1].upper() + " " + match[2]


def record(row, number):
    cells = re.findall(r"<td>(.*?)</td>", row, re.S)
    if len(cells) != 5 or row.count("<td") != 5:
        raise ValueError("Unexpected electrical register columns")
    path, label = one(r'<a href="([^"]+)">([^<]+)</a>', cells[0])
    name = plain(label)
    numbers = [plain(s) for s in cells[1].split("<br>") if s.strip()]
    licensed = plain(cells[4])
    if not name or not re.fullmatch(PROFILE, path) or licensed not in ("Yes", "No"):
        raise ValueError("Unexpected worker name, link or licence flag")
    if number and number.replace(" ", "") not in [s.replace(" ", "").upper() for s in numbers]:
        raise ValueError("Registration number not confirmed in result")
    return {"name": name, "registration_numbers": numbers or None, "town_city": plain(cells[2]) or None,
            "region": plain(cells[3]) or None, "licensed": licensed, "url": ROOT + path}


def parse(body, query, info, today):
    if "Liquid error" in body:
        raise ValueError("EWRB reported an internal page error. Licence unknown.")
    if "</html>" not in body:
        raise ValueError("Incomplete or corrupt EWRB response")
    stamp = one(r"<!-- Generated at ([^<>]+) -->", body)
    info["page_generated"] = stamp
    age = (today - datetime.strptime(stamp, "%m/%d/%Y %I:%M:%S %p").date()).days
    if age < -1:
        raise ValueError("Future EWRB search page")
    visible = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", body, flags=re.I | re.S)
    for field in ("rnumber", "lname"):
        if html.unescape(one(r'name="' + field + r'" value="([^"]*)"', visible)) != query[field]:
            raise ValueError("EWRB did not confirm the search term")
    if 'name="includeall" value="true" checked' not in visible:
        raise ValueError("EWRB did not confirm inclusion of non-current licences")
    message = "Sorry we could not find any records matching your search criteria."
    if re.search(r"""rel\s*=\s*['"]?next\b|class=['"]pagination""", visible, re.I):
        raise ValueError("Unexpected register pagination")
    # Extra filters can silently narrow the result even if the URL was preserved.
    for field in ("fname", "mname", "pname", "city", "pid"):
        if re.search(fr'<input\b[^>]*name="{field}"[^>]*value="[^"]+"', visible):
            raise ValueError("Unexpected register filter")
    if re.search(r"<h[12]\b[^>]*>\s*[^<>]*(?:scheduled maintenance|service unavailable)", visible, re.I):
        raise ValueError("Register search unavailable")
    if re.search(r"""\brole\s*=\s*["']?alert\b[^>]*>\s*(?:search\s+)?"""
                 r"""(?:service unavailable|unable to load|temporarily unavailable)""", visible, re.I):
        raise ValueError("Register search unavailable")
    if message in visible:
        if re.search(r"<(?:h[12]|p|div)\b[^>]*>\s*[^<>]*(?:maintenance|unavailable|unable to load)", visible, re.I):
            raise ValueError("Register search unavailable")
        if "\ufffd" in visible:
            raise ValueError("Corrupt EWRB response")
        panel, = re.findall(r"<h3>\s*Search Results\s*</h3>(.*)", visible, re.S)
        content, close, _ = panel.partition("</div>")
        if (not close or content.strip() != f"<p>{message}</p>" or visible.count(message) != 1
                or re.search(r'id=["\x27]data["\x27]|<tbody|<tr\b|maintenance|unavailable|unable to load', panel, re.I)
                or re.search(r'<table\b[^>]*id=["\x27]data', visible, re.I)):
            raise ValueError("Inconsistent register results")
        info.update(returned=0, total=0, paging_complete=True, partial=False, skipped_count=0, skipped=[],
                    notice="No matching records listed. Registration and licensing unknown. " + NOTICE)
        if age > 1:
            info["notice"] += " Page generated over a day ago."
        return result_envelope([], info)
    table = one(r'<table id="data"[^>]*>(.*?)</table>', visible)
    if re.findall(r"<th [^>]+>([^<]+)</th>", table) != [
            "Full Name", "Registration Number", "Town/City", "Region", "Licensed?"]:
        raise ValueError("Changed EWRB search headers")
    content = one(r"<tbody>(.*?)</tbody>", table)
    blocks = re.findall(r"<tr\b[^>]*>.*?</tr>", content, re.S)
    if len(blocks) != content.count("<tr") or len(blocks) != content.count("</tr>"):
        raise ValueError("Incomplete EWRB table")
    # A second listing of the same profile can conflict even if its flag is unreadable.
    counts = Counter(ROOT + path for block in blocks
                     for path in re.findall(fr'href="({PROFILE})"', block))
    rows, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        try:
            if not block.startswith("<tr>") or "\ufffd" in block:
                raise ValueError("Unreadable row")
            row = record(block, query["rnumber"])
            if counts[row["url"]] > 1:
                raise ValueError("duplicate profile")
            rows.append(row)
        except ValueError as exc:
            skipped.append(f"row {pos} ({exc})")
    if not rows:
        raise ValueError("No verifiable workers in EWRB table")
    info.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                returned=len(rows), total=None, paging_complete=None, notice=NOTICE + (
        " Stale search page. Current licence status unknown." if age > 1 else ""))
    return result_envelope(rows, info)


def run(argv):
    info = provenance(SEARCH, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--surname", help="Last name without wildcards")
    group.add_argument("--number", help="Registration letters and digits")
    parser.add_argument("--literal", action="store_true", help="Keep the surname's original punctuation")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        # Omitting the blank fields can break number searches on the portal.
        query = dict.fromkeys("fname mname lname pname city ltype rclass rnumber pid".split(), "")
        query["includeall"] = "true"
        if args.number is not None:
            if args.literal:
                raise InputError("--literal requires --surname")
            query["rnumber"] = number_term(args.number)
        else:
            term = unicodedata.normalize("NFC", args.surname.strip()) if args.literal else normalise(args.surname)
            if not any(c.isalpha() for c in term) or any(not c.isalpha() and c not in " -'’" for c in term):
                raise InputError("Supply a last name without wildcards")
            query["lname"] = term
        url = SEARCH + "?" + urlencode(query)
        info["source_url"] = url
        body = read_source(url)
        return parse(body, query, provenance(url, OWNER), datetime.now(timezone.utc).date())
    except InputError as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), info)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{OWNER} | {info['source_url']} | retrieved {info['retrieved_at']}")
        print(f"Page generated {info['page_generated']} (zone unspecified) | {info['returned']} rows")
        print(info["notice"])
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
        for row in data["results"]:
            print(f"{row['name']} | {row['town_city'] or 'unknown'} | {row['region'] or 'unknown'}")
            print("  Registration numbers", ", ".join(row["registration_numbers"] or ["unknown"]))
            print(f"  Licensed? {row['licensed']} | {row['url']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
