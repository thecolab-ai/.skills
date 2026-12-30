#!/usr/bin/env python3
"""Find CAB NZ branch listings, including the complete opening hours notice."""
import html
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.cab.org.nz"
URL = "https://www.cab.org.nz/assets/data/locations.json"
OWNER = "Citizens Advice Bureaux New Zealand"
LICENCE = "© CABNZ. Personal or non-commercial use subject to https://www.cab.org.nz/terms-and-conditions/copyright"
NOTICE = ("NZ local hours as listed. Read the entire notice for exceptions. Listings can be closed or outdated. "
          "Confirm with the branch. Directory completeness and current service unknown.")
PAGE = 10


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return plain(text)


def field(value):
    if not isinstance(value, str) or not value.strip() or "<" in value or "\x00" in value or "\ufffd" in value:
        raise ValueError("Invalid listing text")
    return value.strip().replace("\r\n", "\n").replace("\r", "\n")


def branch(entry):
    name = field(entry["Title"])
    slug = field(entry["URLSegment"])
    stamp = datetime.fromisoformat(entry["LastEdited"])
    if (not name.startswith("CAB ") or not re.fullmatch(r"[a-z0-9-]+", slug)
            or not stamp.tzinfo or stamp > datetime.now(timezone.utc)):
        raise ValueError("Unexpected branch name, link or edit date")
    phone = entry["PhoneNumber"]
    mailing = entry.get("MailingAddress")
    if isinstance(mailing, str):
        mailing = mailing.strip()
    return dict(branch=name, address=field(entry["PhysicalAddress"]),
                mailing_address=field(mailing) if mailing else None,
                phone=None if phone in (None, "") else field(phone),
                hours_notice=field(entry["OpeningHours"]), edited=entry["LastEdited"],
                url="https://www.cab.org.nz/location/" + slug)


def parse(data, skipped=None):
    if not isinstance(data, list) or not data:
        raise ValueError("Missing directory")
    if skipped is None:
        skipped = []
    rows, seen = [], set()
    for index, entry in enumerate(data, 1):
        slug = entry.get("URLSegment") if isinstance(entry, dict) else None
        if isinstance(slug, str) and re.fullmatch(r"[a-z0-9-]+", slug.strip()):
            if slug.strip() in seen:
                raise ValueError("Duplicate branch link")
            seen.add(slug.strip())
        try:
            row = branch(entry)
        except (ValueError, KeyError, TypeError, OverflowError):
            name = entry.get("Title") if isinstance(entry, dict) else None
            skipped.append(name.strip() if isinstance(name, str) and name.strip() else f"record {index}")
            continue
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable branch records")
    return rows


def fetch_json():
    body, _, final = nzfetch.fetch_bytes(URL, timeout=15, max_bytes=3000000, allowed_hosts=[HOST],
                                         accept="application/json,*/*", expect_json=True)
    if final.split("#", 1)[0].removesuffix("/") != URL:
        raise ValueError("Redirect changed the requested page")
    return json.loads(body.decode("utf-8"))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="text in a branch name, physical address or hours notice")
    parser.add_argument("--page", type=int, default=1, help="directory page of 10 matches")
    parser.add_argument("--json", action="store_true")
    skipped = []
    try:
        args = parser.parse_args(argv)
        term = fold(args.search or "")
        if args.page < 1 or (args.search is not None and not term):
            raise Invalid("Use nonblank search text and a positive page number")
        data = fetch_json()
        rows = parse(data, skipped)
        matches = []
        for row in rows:
            fields = [k for k in ("branch", "address", "hours_notice") if term and term in fold(row[k])]
            if not term or fields:
                matches.append(dict(row, matched_fields=fields))
        start = (args.page - 1) * PAGE
        if start >= len(matches):
            if skipped:
                raise ValueError("Cannot verify this selection in an incomplete directory")
            raise Invalid("No matching CAB listings on this page. Try a shorter name or page 1.")
        selected = matches[start:start + PAGE]
        complete = start + len(selected) == len(matches)
        latest = max((r["edited"] for r in selected), key=datetime.fromisoformat, default=None)
        meta = provenance(URL, OWNER, latest_data=latest, licence=LICENCE)
        meta.update(listed=len(data), total=len(matches), returned=len(selected), page=args.page,
                    skipped_count=len(skipped), skipped=skipped,
                    next_page=None if complete else args.page + 1, paging_complete=complete, notice=NOTICE)
        if skipped:
            meta["notice"] += f" Skipped {len(skipped)} unverifiable listings: " + ", ".join(skipped)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        meta = provenance(URL, OWNER)
        meta.update(skipped_count=len(skipped), skipped=skipped)
        message = f"Could not verify branch directory ({exc}). Check CAB directly."
        if skipped:
            message += f" Skipped {len(skipped)} listings: " + ", ".join(skipped)
        return error_envelope(6, message, meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["returned"], "of", meta["total"], "matches | page", meta["page"],
              "| next", meta["next_page"] or "none")
        print(meta["notice"])
        for row in data["results"]:
            print("\n" + row["branch"], "| edited", row["edited"], "| phone", row["phone"] or "unknown")
            if row["matched_fields"] == ["hours_notice"]:
                print("Search matched the hours notice only. The branch address may be elsewhere.")
            print("Physical address:", row["address"])
            if row["mailing_address"]:
                print("Mailing address:", row["mailing_address"])
            print(row["hours_notice"], row["url"], sep="\n")
        print(meta["licence"], URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
