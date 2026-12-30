#!/usr/bin/env python3
"""Read public GrantsNT listings, including applicant and supplier notices."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "grantsnt.nt.gov.au"
URL = "https://" + HOST + "/grants"
SEARCH = "https://" + HOST + "/api/v1/grants/search"
OWNER = "Northern Territory Government, GrantsNT"
RIGHTS = "Copyright Northern Territory of Australia. All rights reserved."
ACST = timezone(timedelta(hours=9, minutes=30), "ACST")
PAGE_SIZE = 25
NOTE = ("Directory entries include applicant, supplier and training notices. "
        "Listing does not establish availability or eligibility. Check the notice. "
        "Times in Darwin ACST (UTC+09:30). Caps in AUD only where displayed, otherwise unknown. "
        "Directory update date unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class DuplicateNotice(ValueError):
    """A repeated result invalidates the page sequence, even for a skipped row."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean_text(text, name):
    if not isinstance(text, str) or not text.strip() or re.search(r"[\ufffd\ud800-\udfff]", text):
        raise ValueError(f"Missing or invalid {name}")
    return " ".join(text.split())


def field(obj, name):
    return clean_text(obj.get(name), name)


def local_timestamp(obj, name):
    raw = field(obj, name)
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z", raw):
        raise ValueError(f"Expected UTC {name}")
    return datetime.fromisoformat(raw[:-1] + "+00:00").astimezone(ACST)


def identity(obj, ids, links):
    if not isinstance(obj, dict):
        raise ValueError("Invalid listing")
    number = obj.get("publicContentId")
    valid_id = type(number) is int and number > 0
    slug = obj.get("slug")
    if slug in (None, "") and valid_id:
        slug = str(number)
    url = None
    if isinstance(slug, str) and re.fullmatch(r"[a-zA-Z0-9_-]+", slug):
        url = URL + "/" + slug
    # Each valid identifier still counts when the other one is damaged.
    if (valid_id and number in ids) or url in links:
        raise DuplicateNotice("Repeated notice across search results")
    if valid_id:
        ids.add(number)
    if url:
        links.add(url)
    if not valid_id:
        raise ValueError("Missing notice identifier")
    if not url:
        raise ValueError("Invalid notice link")
    return number, url


def notice_details(obj, warnings):
    """Keep the directory's audience labels separate from individual eligibility."""
    def optional(key, expected):
        value = obj.get(key)
        if value is None:
            return None
        try:
            if not isinstance(value, expected):
                raise ValueError
            if expected is list:
                return [clean_text(c, "category") for c in value]
            if expected is str:
                return clean_text(value, key)
            return value
        except ValueError:
            warnings.append(f"Unrecognised {key}")
            return None

    return dict(notice_type=optional("publicContentTypeDescription", str),
                categories=optional("categories", list),
                individual_flag=optional("isIndividualEligible", bool),
                organisation_flag=optional("isOrganisationEligible", bool))


def record(obj, now, number, url):
    start = local_timestamp(obj, "applicationsOpen")
    end = local_timestamp(obj, "applicationsClose")
    if end <= start:
        raise ValueError("Reversed dates")
    warnings = []
    if end <= now:
        warnings.append("Listed deadline has passed")
    if start > now:
        warnings.append("Listed opening is in the future")
    # Match the directory's display condition. A value alone is not public advertising.
    cap = None
    if obj.get("showGlobalMaxFunding") is True:
        value = obj.get("globalFundingMax")
        if type(value) in (float, int) and math.isfinite(value) and value > 0:
            cap = value
        elif value not in (0, None):
            warnings.append("Unrecognised funding cap")
    elif obj.get("showGlobalMaxFunding") is not False:
        warnings.append("Funding display flag unknown")
    return dict(id=number, title=field(obj, "title"), agency=field(obj, "agency"),
                opens=start.isoformat(), closes=end.isoformat(), advertised_max_aud=cap,
                url=url, warnings=warnings, **notice_details(obj, warnings))


def directory(now):
    rows, skipped, ids, links = [], [], set(), set()
    total = None
    for page in range(1, 11):
        # The public search sends its filters as JSON. No user text leaves this process.
        query = dict(agencies=[], categories=[], beneficiaries=[], publicContentTypes=[],
                     pageSize=PAGE_SIZE, page=page, sortColumn="PublishDateFrom", sortDirection=2,
                     keywords="", contentSlug="")
        body, _, final = nzfetch.fetch_bytes(
            SEARCH, data=json.dumps(query).encode(), headers={"Content-Type": "application/json"},
            accept="application/json,*/*", expect_json=True, allowed_hosts={HOST},
            timeout=15, max_bytes=1_800_000)
        target = urlsplit(final)
        if (target.scheme != "https" or target.hostname != HOST or target.port not in (None, 443)
                or target.path.rstrip("/") != urlsplit(SEARCH).path or target.query):
            raise ValueError("GrantsNT search endpoint changed")
        data = json.loads(body.decode("utf-8"))
        if (not isinstance(data, dict) or set(data) != {"totalRecords", "results"}
                or not isinstance(data["results"], list)):
            raise ValueError("Changed search response")
        size, entries = data.get("totalRecords"), data["results"]
        offset = (page - 1) * PAGE_SIZE
        if (type(size) is not int or size < offset or total not in (None, size)
                or len(entries) != min(size - offset, PAGE_SIZE)):
            raise ValueError("Missing or inconsistent page totals")
        total = size
        for position, item in enumerate(entries, offset + 1):
            try:
                number, url = identity(item, ids, links)
                row = record(item, now, number, url)
            except DuplicateNotice:
                raise
            except (ValueError, OverflowError) as exc:
                try:
                    title = field(item, "title") if isinstance(item, dict) else None
                except ValueError:
                    title = None
                skipped.append(dict(position=position, title=title, reason=str(exc)))
                continue
            rows.append(row)
        if offset + len(entries) == total:
            if total and not rows:
                raise ValueError("No verifiable listings")
            return rows, skipped, page
    raise ValueError("Over ten pages of listings")


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="part of a program title or agency name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Enter non-blank search text")
        rows, skipped, pages = directory(now or datetime.now(ACST))
        selected = [r for r in rows if term in plain(r["title"]) or term in plain(r["agency"])]
        meta = provenance(URL, OWNER, licence=RIGHTS)
        meta.update(total=len(rows) + len(skipped), returned=len(selected), pages=pages, paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, note=NOTE,
                    timezone="Australia/Darwin", currency="AUD")
        if not rows:
            meta["note"] += " No grant notices listed. Confirm opportunities with GrantsNT."
        elif not selected:
            return error_envelope(6 if skipped else 2, "No verified match in partial directory" if skipped
                                  else "No matching GrantsNT listing", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify GrantsNT search: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(OWNER, RIGHTS, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "notices across", m["pages"], "pages.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(r["title"], r["agency"], r["url"], sep=" | ")
            flags = {True: "yes", False: "no", None: "unknown"}
            print(r["notice_type"] or "Unknown notice type", "| Categories", ", ".join(r["categories"] or []) or "unknown",
                  "| Directory flags | individual", flags[r["individual_flag"]],
                  "| organisation", flags[r["organisation_flag"]])
            print("Opens", r["opens"], "| closes", r["closes"], "| advertised maximum AUD",
                  r["advertised_max_aud"] or "unknown")
            for warning in r["warnings"]:
                print("Warning", warning)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
