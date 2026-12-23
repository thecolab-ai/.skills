#!/usr/bin/env python3
"""Find public council contact details in the Queensland Local Government Directory."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.dlgwv.qld.gov.au"
DIRECTORY = "https://www.dlgwv.qld.gov.au/local-government/for-the-community/local-government-directory/search-the-local-government-directory"
DETAIL = DIRECTORY.rsplit("/", 1)[0] + "/lg-directory-config/get-lga-json?lgacode="
OWNER = "Queensland Government"
CONTACTS = ("contact_phone", "contact_email", "contact_url", "address_physical", "address_postal")
NOTICE = "Date applies to the directory page only. Individual contact currency unknown."
ENTRY_COUNT = 78  # 77 councils and Weipa Town


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(value):
    if not isinstance(value, str) or "\ufffd" in value:
        raise ValueError("invalid directory field")
    text = " ".join(html.unescape(re.sub(r"<br\s*/?>", " ", value, flags=re.I)).split())
    if "<" in text or ">" in text:
        raise ValueError("unexpected markup")
    return text or None


def directory(page):
    select = re.search(r'<select id="councilSelectDropdown">(.*?)</select>', page, re.S)
    stamp = re.search(r"Last updated:</span>\s*(\d{1,2} [A-Za-z]+ \d{4})\s*</p>", page)
    if not select or not stamp:
        raise ValueError("missing directory or update date")
    updated = datetime.strptime(stamp[1], "%d %b %Y").date()
    age = datetime.now(timezone(timedelta(hours=10))).date() - updated
    if not 0 <= age.days <= 366:
        raise ValueError("directory page future dated or more than one year old")
    options = re.findall(r'<option value="(\d+)">([^<]+)</option>', select[1])
    rows = [dict(lga_code=code, name=clean(name)) for code, name in options]
    if (len(rows) != ENTRY_COUNT or len(set(r["lga_code"] for r in rows)) != ENTRY_COUNT
            or len(set(r["name"] for r in rows)) != ENTRY_COUNT or any(not r["name"] for r in rows)):
        raise ValueError("incomplete or changed council list")
    return rows, updated.isoformat()


def details(row, data):
    contact = data["matrix"]
    if any(row[key] != clean(contact[key]) for key in ("name", "lga_code")):
        raise ValueError("contact record does not match the selected organisation")
    values = {key: clean(contact[key]) for key in CONTACTS}
    if not any(values.values()):
        raise ValueError("empty contact record")
    return {**row, **values}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--search", help="find directory names and codes containing this name")
    group.add_argument("--council", help="unique name fragment or exact directory code for contacts")
    parser.add_argument("--json", action="store_true")
    url = DIRECTORY
    try:
        args = parser.parse_args(argv)
        term = " ".join((args.search if args.search is not None else args.council).casefold().split())
        if not term:
            raise InvalidInput("supply a name or directory code")
        entries, date = directory(nzfetch.fetch_text(url, timeout=20, allowed_hosts=[HOST]))
        rows = [r for r in entries if term in r["name"].casefold() or term == r["lga_code"]]
        if not rows:
            raise InvalidInput("no matching directory entry, check spelling or try a shorter council name")
        if args.council:
            if len(rows) != 1:
                raise InvalidInput(f"{len(rows)} directory matches, use --search then --council with one code")
            url = DETAIL + rows[0]["lga_code"]
            rows = [details(rows[0], nzfetch.fetch_json(url, timeout=20, allowed_hosts=[HOST]))]
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid directory data: "}
        message = prefix.get(code, "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(url, OWNER, licence="CC BY 4.0 unless otherwise noted", latest_data=date)
    meta.update(directory_url=DIRECTORY, directory_entries=len(entries), total_count=len(rows),
                paging_finished=True, warning=NOTICE)
    if args.json:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        print(f"{OWNER} | {url}\nDirectory updated {date} | retrieved {meta['retrieved_at']}\n{NOTICE}")
        print(f"{len(rows)} matches in {len(entries)} directory entries (all matches shown)")
        for row in rows:
            print(f"{row['name']} ({row['lga_code']})")
            if args.council:
                for key in CONTACTS:
                    print(f"  {key.replace('_', ' ')}: {row[key] or 'unknown'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
