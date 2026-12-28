#!/usr/bin/env python3
"""Canonical Python CLI for au-market-notices."""
from __future__ import annotations

import argparse
import html
import unicodedata
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://nemweb.com.au/Reports/Current/Market_Notice/"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
FETCH = dict(allowed_hosts={"nemweb.com.au"}, timeout=12)
LINK = re.compile(
    r'(\w+, \w+ \d+, \d{4} \d\d:\d\d [AP]M)\s+\d+ <A HREF="'
    r'(/Reports/CURRENT/Market_Notice/(NEMITWEB1_MKTNOTICE_\d{8}\.R(\d+)))">\3</A>', re.I)
NOTE = ("Ordered by file date then ID, descending. Later notices can change or cancel earlier ones. "
        "Current operating conditions are unknown.")


def download(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **FETCH, **options)
    target = urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != "nemweb.com.au"
            or unquote(target.path).lower().removesuffix("/") != urlsplit(url).path.lower().removesuffix("/")):
        raise ValueError("Unexpected AEMO redirect")
    if target.query:
        raise ValueError("Unexpected query in source redirect")
    return body


def now():
    return datetime.now(AEST)


def notice_id(value):
    text = unicodedata.normalize("NFKD", html.unescape(value))
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = text.strip().strip("\"'\u0060‘’“”").strip()
    match = re.fullmatch(r"(?:\.?[Rr](?:\s*[-\u2010-\u2015])?\s*|#\s*)?([0-9]+)", text)
    if not match:
        raise InputError("Expected numeric notice ID")
    return match[1]


def citations(body):
    # Keep dates, times and other numbers in the prose out of the ID list.
    number = r"(?:#[ \t]*)?([0-9]+)\b(?![/:.-][0-9])"
    first = re.compile(r"\bmarket[ \t]+notice(s?)\b[ \t]+(?:nos?\.?[ \t]*)?" + number, re.I)
    following = re.compile(r"[ \t]*(?:,|and\b|&)[ \t]*" + number, re.I)
    ids = []
    for match in first.finditer(body):
        ids.append(match[2])
        if match[1]:
            end = match.end()
            while more := following.match(body, end):
                ids.append(more[1])
                end = more.end()
    return list(dict.fromkeys(ids))


def directory(page):
    if not page.rstrip().endswith("</html>"):
        raise ValueError("Incomplete market notice index")
    body, = re.findall(r"<pre>(.*?)</pre>", page, re.S)
    links = {}
    for entry in re.split("<br>", body, flags=re.I):
        entry = entry.strip()
        if not entry or entry == '<A HREF="/Reports/CURRENT">[To Parent Directory]</A>':
            continue
        match = LINK.fullmatch(entry)
        if not match or match[4] in links:
            raise ValueError("Unexpected or duplicate entry in market notice index")
        file_day = datetime.strptime(match[3].split(".")[0][-8:], "%Y%m%d").date()
        links[match[4]] = (file_day, "https://nemweb.com.au" + match[2])
    if len(re.findall(r"<a\b", page, re.I)) != len(re.findall(r"<a\b", body, re.I)) or re.search(
            r"<link\b[^>]*\brel\s*=\s*['\"]?(?:next|prev|previous)\b", page, re.I):
        raise ValueError("Unexpected links or pagination outside market notice index")
    ids = sorted(links, key=lambda k: (links[k][0], int(k)), reverse=True)
    if not ids:
        # Distinguish an empty directory from an error page with an empty pre block.
        shell = page.replace("<pre>" + body + "</pre>", "<pre></pre>")
        if not re.fullmatch(
                r"<html>\s*(?:<head>\s*<title>nemweb\.com\.au - /Reports/CURRENT/Market_Notice/</title>"
                r".*?</head>\s*)?<body>\s*"
                r"<h1>nemweb\.com\.au - /Reports/CURRENT/Market_Notice/</h1>\s*<hr>\s*"
                r"<pre></pre>\s*(?:<hr>\s*)?</body>\s*</html>", shell.strip(), re.I | re.S):
            raise ValueError("Unverified market notice index")
    elif links[ids[0]][0] > now().date():
        raise ValueError("Future market notice index")
    return ids, links


def notice(identifier, file_day, url, data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    if any(not c.isprintable() and not c.isspace() for c in text) or "\ufffd" in text:
        raise ValueError("Invalid notice text")
    blocks = [b.strip() for b in re.split(r"(?m)^-{67}\r?$", text)]
    if (len(blocks) != 7 or blocks[:2] != ["", "MARKET NOTICE"]
            or blocks[-2:] != ["END OF REPORT", ""]):
        raise ValueError("Incomplete market notice")
    fields = {}
    for line in (blocks[2] + "\n" + blocks[3]).splitlines():
        key, sep, value = line.partition(":")
        if not sep or not value.strip() or key.strip() in fields:
            raise ValueError("Missing or repeated notice header")
        fields[key.strip()] = value.strip()
    if fields["From"] != "AEMO" or fields["To"] != "NEMITWEB1" or fields["Notice ID"] != identifier:
        raise ValueError("Wrong market notice or ID")
    created = datetime.strptime(fields["Creation Date"], "%d/%m/%Y %H:%M:%S").replace(tzinfo=AEST)
    issued = datetime.strptime(fields["Issue Date"], "%d/%m/%Y").date()
    reason, sep, body = blocks[4].partition(":")
    if reason.strip() != "Reason" or not sep or not body.strip() or created > now() or issued > now().date():
        raise ValueError("Missing notice reason or future notice")
    return dict(notice_id=identifier, file_date=file_day.isoformat(), created_at=created.isoformat(),
                issue_date=issued.isoformat(), type_id=fields["Notice Type ID"],
                type_description=fields["Notice Type Description"], reference=fields["External Reference"],
                reason=body.strip().replace("\r\n", "\n"), source_url=url,
                referenced_notice_ids=citations(body))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="AEMO NEM market notices, two per page", allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--id", type=notice_id, help="single listed notice ID")
    mode.add_argument("--before", type=notice_id, help="next two older listings after this ID")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-market-notices: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        ids, links = directory(download(SOURCE_URL, max_bytes=1_000_000).decode("utf-8-sig"))
        if (ids or args.before) and (args.id or args.before) and (args.id or args.before) not in links:
            raise InputError("Notice ID absent from this directory. Check AEMO archives.")
        start = ids.index(args.before) + 1 if args.before else 0
        selected = [args.id] if args.id and ids else ids[start:start + 2]
        if ids and not selected:
            raise InputError("No older entries in the current directory")
        results, skipped = [], []
        for k in selected:
            file_day, url = links[k]
            data = download(url, max_bytes=100_000)
            if not data.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"-" * 67):
                raise ValueError(f"Unrecognised notice response for {k}")
            try:
                results.append(notice(k, file_day, url, data))
            except (ValueError, KeyError) as exc:
                if len(selected) == 1:
                    raise ValueError(f"Notice {k}: {exc}") from exc
                skipped.append(k)
        if selected and not results:
            raise ValueError("Invalid notices: " + ", ".join(skipped))
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError) as exc:
        return fail(6, f"Cannot verify AEMO notice data: {exc}")

    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=links[ids[0]][0].isoformat() if ids else None)
    cursor = selected[-1] if not args.id and start + len(selected) < len(ids) else None
    meta.update(total=len(ids), returned=len(results), next_before=cursor, paging_finished=cursor is None,
                skipped=len(skipped), skipped_ids=skipped,
                first_listed_id=ids[0] if ids else None, partial=len(results) < len(ids), warning=NOTE)
    if skipped:
        meta["warning"] += f" Invalid notices skipped ({len(skipped)}): {', '.join(skipped)}."
    if not ids:
        meta["warning"] += " No notices listed. Market conditions unknown."
    elif now().date() - links[ids[0]][0] > timedelta(days=2):
        meta["warning"] += " Stale index. Latest listing is over two days old."
    if args.json:
        print(json.dumps(result_envelope(results, meta), ensure_ascii=False))
    else:
        if ids:
            print(f"AEMO | {len(results)} of {len(ids)} listings | first file {ids[0]} dated {meta['latest_data']}")
        print(f"{meta['warning']} Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
        for row in results:
            print(f"\n{row['notice_id']} | {row['type_id']} | {row['type_description']} | {row['source_url']}")
            print(f"Issued {row['issue_date']} | created {row['created_at']} (AEST) | file date {row['file_date']}")
            if row["referenced_notice_ids"]:
                print("Market notices cited:", ", ".join(row["referenced_notice_ids"]))
            print(row["reference"], row["reason"], sep="\n")
        if cursor:
            print(f"\nMore listings: --before {cursor}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
