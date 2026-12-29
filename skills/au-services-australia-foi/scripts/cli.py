#!/usr/bin/env python3
"""Find disclosures on the Services Australia FOI log."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

NEXT_PAGE = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=\s|["'])|next(?=\s|>))""", re.I)

ROOT = "https://www.servicesaustralia.gov.au"
INDEX = ROOT + "/freedom-information-disclosure-log"
OWNER = "Services Australia"
TERMS = "© Commonwealth of Australia, Services Australia, CC BY 4.0 with exclusions"
CONTACT = "/freedom-information-disclosure-log?context=64107#contactus"
LEX_PREFIX = r"LEX\s*(?:[-\u2010-\u2015\u2212]\s*)?"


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
    plain = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())
    return re.sub(r"\s+([.,:;!?])", r"\1", plain)


def search_key(value):
    return re.sub(r"\blex(?=[0-9])", "lex ", plain(value))


def date_of(value):
    return datetime.strptime(value, "%d %B %Y").date()


def parse_row(record):
    cells = re.fullmatch(r"\s*<td>([^<>]+)</td>\s*<td>(.*?)</td>\s*", record, re.S)
    if not cells or record.count("<td") != 2 or record.count("</td>") != 2:
        raise ValueError("Malformed disclosure row")
    published, body = cells.groups()
    detail = clean(body)
    # Keep word boundaries such as the apostrophe in "LEX 92054’s release".
    refs = list(dict.fromkeys(re.findall(r"\b" + LEX_PREFIX + r"([0-9]+)\b", detail, re.I)))
    links = re.findall(r'<a\b[^>]*\bhref="([^"]+)"', body)
    if not refs or len(links) != 1 or body.count("</a>") != 1 or "Exemptions" not in detail:
        raise ValueError("Missing or changed LEX reference, release details or link")
    href = html.unescape(links[0])
    if re.fullmatch(r"/sites/default/files/\d{4}-\d\d/[\w.-]+\.pdf", href):
        access = "pdf"
    elif href == CONTACT and "upon request" in detail.casefold():
        access = "request"
    else:
        raise ValueError("Unrecognised disclosure access method")
    return dict(published=date_of(published.strip()).isoformat(), detail=detail,
                lex_mentions=refs, access=access, url=ROOT + href)


def parse_log(text):
    text = visible_html(text, retain_hidden=r'<tr\b')
    text = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", text, flags=re.S | re.I)
    if ("</html>" not in text or text.count("<table") != 1
            or NEXT_PAGE.search(text) or "pager__item" in text):
        raise ValueError("Incomplete, paginated or changed Services Australia page")
    table = re.search(r"Current disclosures.*?<table\b[^>]*>(.*?)<tbody>(.*?)</tbody>\s*"
                      r"</table>.*?Archived disclosures.*?Page last updated:\s*([^.]+)\.", text, re.S)
    if not table or clean(table[1]) != "Published date Detail":
        raise ValueError("Expected current disclosures with publication dates and details")
    body = table[2]
    if "\ufffd" in text[:table.start(2)] or "\ufffd" in text[table.end(2):]:
        raise ValueError("Unreadable disclosure page outside the rows")
    pattern = r"<tr\b([^>]*)>(.*?)</tr>"
    records = re.findall(pattern, body, re.S)
    if re.sub(pattern, "", body, flags=re.S).strip() or len(records) != body.count("<tr"):
        raise ValueError("Missing or incomplete disclosure rows")
    updated = date_of(table[3])
    rows, skipped, seen = [], [], set()
    for number, (attributes, record) in enumerate(records, 1):
        if attributes.strip() or "\ufffd" in record:
            skipped.append(number)
            continue
        try:
            row = parse_row(record)
        except ValueError:
            skipped.append(number)
            continue
        key = row["published"], row["detail"]
        if row["published"] > updated.isoformat() or key in seen:
            skipped.append(number)
            continue
        seen.add(key)
        rows.append(row)
    if not rows and (skipped or re.search(r"unavailable|unable to load|maintenance|access denied|<td\b",
                                          text[table.start():table.end()], re.I)):
        raise ValueError("No readable disclosures")
    return rows, updated, skipped


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"),
            sorted(parse_qsl(parts.query, keep_blank_values=True)))


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.servicesaustralia.gov.au"}, timeout=18, max_bytes=2_000_000,
        expect_json=False)
    # Services Australia adds the disclosure log's navigation context.
    if request_key(final) not in (request_key(url), request_key(url + "?context=64107")):
        raise ValueError("Redirect changed the requested source or filters")
    return body.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("subject", nargs="?", help="text anywhere in the disclosure details")
    parser.add_argument("--lex", help="exact number mentioned, optionally prefixed by LEX")
    parser.add_argument("--access", choices=("pdf", "request"))
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.limit <= 100 or args.offset < 0:
            raise InputError("Use --limit 1–100 and a nonnegative --offset")
        if args.subject is not None and not search_key(args.subject):
            raise InputError("Subject cannot be blank")
        if args.lex is not None:
            reference = args.lex.strip()
            if (reference[:1], reference[-1:]) in {('"', '"'), ("'", "'"), ("“", "”"), ("‘", "’")}:
                reference = reference[1:-1].strip()
            match = re.fullmatch(r"(?:" + LEX_PREFIX + r")?([0-9]+)", reference, re.I)
            if not match:
                raise InputError("Use a LEX reference such as 92581 or LEX 92581")
            args.lex = match[1]
        text = fetch(INDEX)
        rows, updated, skipped = parse_log(text)
        age = (datetime.now(ZoneInfo("Australia/Sydney")).date() - updated).days
        if age < 0:
            raise ValueError("Future page update")
        if not rows and args.offset:
            raise InputError("Offset past empty disclosure table")
        if rows and not skipped and args.lex and not any(args.lex in r["lex_mentions"] for r in rows):
            raise InputError("LEX number absent from current table. Archives and unlisted references unknown.")
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(INDEX, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))

    subject = search_key(args.subject or "")
    matches = [r for r in rows if subject in search_key(r["detail"])
               and (not args.lex or args.lex in r["lex_mentions"])
               and (not args.access or args.access == r["access"])]
    results = matches[args.offset:args.offset + args.limit]
    end = args.offset + len(results)
    meta = provenance(INDEX, OWNER, licence=TERMS, latest_data=updated.isoformat())
    meta.update(total=len(rows), matched=len(matches), returned=len(results), offset=args.offset,
                next_offset=end if end < len(matches) else None, paging_complete=not skipped, skipped=skipped,
                skipped_count=len(skipped),
                latest_publication=max((r["published"] for r in rows), default=None),
                scope="Current table only. LEX mentions include cross-references. Archives excluded.")
    warnings = []
    if skipped:
        warnings.append(f"Partial log. Skipped disclosure rows {skipped}. Additional matches unknown.")
    if age > 60:
        warnings.append("Page over 60 days old. Freshness unknown.")
    if not results and skipped:
        return error_envelope(6, f"Skipped disclosure rows {skipped} may match", meta)
    if not rows:
        warnings.append("No current disclosures listed. Archived and unpublished releases unknown.")
    elif not matches:
        warnings.append("No matches among readable rows. Older releases may be archived.")
    elif not results:
        warnings.append("Offset past last matching disclosure.")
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
              f"Updated {meta['latest_data']}. {meta['scope']}")
        for warning in meta.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(f"{row['published']} | {row['access']} | {row['detail']}\n{row['url']}")
        if meta["next_offset"] is not None:
            print("Continue with --offset", meta["next_offset"])
        print(f"{TERMS} | {INDEX} | retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
