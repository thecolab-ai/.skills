#!/usr/bin/env python3
"""Find Australian DFAT disclosure log entries by FOI request or printed number."""
import unicodedata
import argparse
import html
import json
import re
import sys
from urllib.parse import urlsplit
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.dfat.gov.au"
INDEX = ROOT + "/about-us/corporate/freedom-of-information/foi-disclosure-log"
OWNER = "Department of Foreign Affairs and Trade website – www.dfat.gov.au"
TERMS = "CC BY 4.0 with exclusions"
ARCHIVES = ("2023", "2024", "2025")
ACCESS = r"Date of access(?:<sup>1</sup>|1)?</h[34]>"
SUBJECT = r"FOI request(?:<sup>2</sup>|2)?</h[34]>"
FILES = r"Information published in the disclosure log(?:<sup>3</sup>|3)?</(?:h[34]|strong)>"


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def attachments(block):
    links = re.findall(r'<a\b[^>]*\bhref="([^"]*)"[^>]*>(.*?)</a>', block, re.S)
    if not links or len(links) != block.count("</a>"):
        raise ValueError("Incomplete disclosure link list")
    files = []
    for path, label in links:
        path = html.unescape(path).strip().removeprefix(ROOT)
        if path in ("mailto:foi@dfat.gov.au", "foi@dfat.gov.au"):
            if len(links) != 1 or "If you wish to obtain copies" not in clean(block):
                raise ValueError("Unexpected contact instructions")
            return "request", []
        if not clean(label):
            raise ValueError("Missing disclosure file label")
        valid = re.fullmatch(r"/sites/default/files/(?:[\w.-]|%20)+\.pdf", path, re.I)
        files.append(dict(label=clean(label), url=ROOT + path if valid else None))
    return ("pdf" if all(f["url"] for f in files) else "unknown"), files


def parse_entry(block):
    heading, rest = re.split(ACCESS, block)
    reference = clean(heading).lstrip(": ")
    if not re.match(r"(?:LEX\s*|CON)?\d+\b", reference):
        raise ValueError("Unrecognised reference heading")
    raw_dates, body = re.split(SUBJECT, rest)
    dates = [datetime.strptime(d, "%d %B %Y").date().isoformat()
             for d in clean(raw_dates).split(" and ")]
    request, publication = re.split(FILES, body)
    subject, _, note = request.partition("<h3>Note regarding this release</h3>")
    if note and not clean(note):
        raise ValueError("Missing request or release note")
    access, files = attachments(publication)
    row = dict(reference=reference, access_dates=dates, request=clean(subject) or None, note=clean(note) or None,
               publication=clean(publication), access=access, files=files)
    if not row["request"]:
        row["warnings"] = ["Request text missing. Subject unknown."]
    if access == "unknown":
        row.setdefault("warnings", []).append("Unrecognised PDF path. URL withheld, check the log.")
    return row


def parse_log(page, archive, skipped=None, today=None):
    page = visible_html(page)
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if (not page.rstrip().endswith("</html>") or "\ufffd" in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|\bpager__item\b""", page, re.I)):
        raise ValueError("Incomplete or paginated disclosure log")
    titles = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    body, end, _ = page.partition("<h2>Older disclosure logs</h2>")
    expected = "FOI disclosure log" + (" " + archive if archive else "")
    if [clean(t) for t in titles if clean(t).startswith("FOI disclosure log")] != [expected] or not end:
        raise ValueError("Wrong or truncated disclosure log")
    markers = list(re.finditer("FOI Reference number", body))
    if not markers or (not archive and len(markers) != body.count('class="views-row"')):
        raise ValueError("Missing or mismatched disclosure headings")
    if any(len(re.findall(pattern, body)) > len(markers) for pattern in (ACCESS, SUBJECT, FILES)):
        raise ValueError("Unaccounted disclosure fields")
    ids = Counter(m[1] or m[2] or m[3] for m in re.finditer(
        r"""\sid\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""", page, re.I))
    rows = []
    for i, marker in enumerate(markers):
        end = markers[i + 1].start() if i + 1 < len(markers) else len(body)
        block = body[marker.end():end]
        try:
            row = parse_entry(block)
            if archive and any(not day.startswith(archive + "-") for day in row["access_dates"]):
                raise ValueError("Access date outside the selected archive")
            if today and max(row["access_dates"]) > today.isoformat():
                raise ValueError("Future access date")
        except ValueError:
            heading = clean(block.split("</", 1)[0]).lstrip(": ")[:120]
            skipped.append(f"entry {i + 1} ({heading or 'unknown reference'})")
            continue
        anchor = re.search(r'<h[23] id="([a-zA-Z0-9_-]+)">\s*(?:<span>)?$',
                           body[max(0, marker.start() - 150):marker.start()])
        if anchor and ids[anchor[1]] == 1:
            row["entry_url"] = INDEX + ("-" + archive if archive else "") + "#" + anchor[1]
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable disclosure records")
    counts = Counter(r["reference"] for r in rows)
    for row in rows:
        if counts[row["reference"]] > 1:
            row.setdefault("warnings", []).append("Repeated reference in source. Check before counting releases.")
    return rows


def matches_number(reference, number):
    # Keep digit-only lookup independent of separators in compound headings.
    if number.isdigit():
        return number in re.findall(r"\d+", reference)
    prefix = ""
    for item in re.split(r"[,;/&]|\band\b", reference, flags=re.I):
        match = re.match(r"\s*(LEX|CON)?\s*([0-9]+)\b", item, re.I)
        if not match:
            break
        prefix = (match[1] or prefix).upper()
        if number == prefix + match[2]:
            return True
    return False


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("subject", nargs="?", help="substring of the request text")
    parser.add_argument("--number", help="printed reference or digits, e.g. LEX10921")
    parser.add_argument("--archive", choices=ARCHIVES, help="read one archive instead of the main log")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.archive:
            url += "-" + args.archive
        if not 1 <= args.limit <= 100 or args.offset < 0:
            raise InputError("Use --limit 1–100 and a nonnegative --offset")
        if args.subject is not None and not plain(args.subject):
            raise InputError("Subject cannot be blank")
        if args.number is not None:
            number = re.fullmatch(r"(?:(LEX|CON)(?:\s*[-\u2010-\u2015\u2212])?\s*)?([0-9]+)",
                                  args.number.strip().upper())
            if not number:
                raise InputError("Use digits with an optional LEX or CON prefix")
            args.number = (number[1] or "") + number[2]
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.dfat.gov.au"}, timeout=18, max_bytes=4_000_000)
        expected, actual = urlsplit(url), urlsplit(final)
        if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.query
                or actual.path.removesuffix("/") != expected.path.removesuffix("/")):
            raise ValueError("Unexpected redirect away from the requested source")
        page = body.decode("utf-8")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        skipped = []
        rows = parse_log(page, args.archive, skipped, today)
        newest = max(d for r in rows for d in r["access_dates"])
        age = (today - datetime.fromisoformat(newest).date()).days
        candidates = [r for r in rows if not args.number or matches_number(r["reference"], args.number)]
        if not candidates and not skipped:
            raise InputError("Number absent from this log. Other logs unknown.")
    except (ValueError, nzfetch.FetchError, ZoneInfoNotFoundError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))

    subject = plain(args.subject)
    missing = [r["reference"] for r in candidates if not r["request"]]
    matches = [r for r in candidates if subject in plain(r["request"] or "")]
    meta = provenance(url, OWNER, licence=TERMS, latest_data=newest)
    warnings = []
    if skipped:
        meta.update(partial=True, skipped=len(skipped), skipped_entries=skipped)
        warnings.append(f"Skipped {len(skipped)} unverifiable disclosures. Latest date covers verified entries only. " + ", ".join(skipped))
    if subject and missing:
        meta.update(partial=True, missing_request_references=missing)
        warnings.append(f"Partial subject search. {len(missing)} entries lack request text. " + ", ".join(missing))
    if warnings and args.offset >= len(matches):
        return error_envelope(6, "Cannot verify a match. " + " ".join(warnings), meta)
    if args.offset and args.offset >= len(matches):
        return error_envelope(2, "Offset past last matching disclosure", meta)
    results = matches[args.offset:args.offset + args.limit]
    end = args.offset + len(results)
    meta.update(total=len(rows) + len(skipped), matched=len(matches), returned=len(results), offset=args.offset,
                next_offset=end if end < len(matches) else None, paging_complete=True,
                missing_request_text=len(missing),
                scope="One DFAT log only. Access dates may precede publication. Files have not been opened.")
    if not args.archive and age > 60:
        warnings.append("Latest access date over 60 days old. Freshness unknown.")
    if not matches:
        warnings.append("No matching request in this log. Other logs unknown.")
    if warnings:
        meta["warnings"] = warnings
    return result_envelope(results, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['returned']} shown, {meta['matched']} matched in {meta['total']} rows. "
              f"Latest access {meta.get('latest_data') or 'unknown'}. {meta['scope']}")
        for warning in meta.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(row["reference"], ", ".join(row["access_dates"]), row["request"] or "Request unknown", sep=" | ")
            if row.get("entry_url"):
                print(row["entry_url"])
            if row["note"]:
                print(row["note"])
            print(row["access"], row["publication"])
            for file in row["files"]:
                print(file["label"], file["url"] or "URL unknown")
            for warning in row.get("warnings", []):
                print(warning)
        if meta["next_offset"] is not None:
            print("Continue with --offset", meta["next_offset"])
        print(OWNER, TERMS, meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
