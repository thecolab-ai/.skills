#!/usr/bin/env python3
"""Find KidSport approved clubs by club name in Western Australia."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "kidsport.dlgsc.wa.gov.au"
FINDER = f"https://{HOST}/find-a-club/"
API = f"https://{HOST}/api/find-a-club-search/"
OWNER = "Department of Creative Industries, Tourism and Sport, Government of Western Australia"
RIGHTS = "Commercial reuse requires prior written permission unless an exception applies"
LIMIT = 50
NOTE = ("WA KidSport finder. Source gives no update date. The keyword can match a registered name "
        "different from the displayed name. Listed locality may differ from activity sites. "
        "Confirm current approval and availability with the program.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(value):
    if not isinstance(value, str) or re.search(r"[<>\x00\ufffd]", value):
        raise ValueError("Unreadable club label")
    return " ".join(value.split()) or None


def identifier(record):
    value = record.get("Id") if isinstance(record, dict) else None
    return value if isinstance(value, str) and value.strip() else None


def club(record, counts):
    key = identifier(record)
    if not key or counts[key] != 1:
        raise ValueError("Missing or repeated club identifier")
    if record.get("KidSport") != "Approved" or record.get("Status") != "Complete":
        raise ValueError("Unconfirmed approval")
    name = label(record.get("PreferredName"))
    if not name:
        raise ValueError("Missing club name")
    # Match the finder's display of the preferred name, not arbitrary URL escapes.
    name = name.replace("%27", "'").replace("%26", "&").replace("%2F", "/")
    sports = [label(record[f"Sports{i}"]) for i in range(1, 6)]
    return dict(name=name, kidsport=record["KidSport"], sports=[s for s in sports if s],
                season=label(record["Season"]), suburb=label(record["Suburb"]),
                local_government=label(record["LocalGovernment"]))


def parse(data, keyword, page):
    # The portal echoes XML entities escaped again for HTML.
    if (not isinstance(data, dict) or "error" in data or type(data.get("page")) is not int or data["page"] != page
            or not isinstance(data.get("keyword"), str)
            or html.unescape(html.unescape(data["keyword"])) != keyword):
        raise ValueError("Unexpected search term or page")
    block = data["clubs"]
    total, more, records = block["totalcount"], block["morerecords"], block["data"]
    if type(total) is not int or not 0 <= total < 5000 or not isinstance(records, list):
        raise ValueError("Unverified or capped source count")
    start = (page - 1) * LIMIT
    if len(records) != max(0, min(LIMIT, total - start)) or more is not (start + LIMIT < total):
        raise ValueError("Truncated or inconsistent club page")
    results, skipped = [], []
    counts = Counter(map(identifier, records))
    for pos, raw in enumerate(records, start + 1):
        try:
            results.append(club(raw, counts))
        except (KeyError, ValueError) as exc:
            name = raw.get("PreferredName") if isinstance(raw, dict) else None
            skipped.append(dict(position=pos, name=name if isinstance(name, str) else None, reason=str(exc)))
    return results, skipped, total, more


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("keyword", help="part of a club name")
    parser.add_argument("--page", type=int, default=1, help="page of 50 listings, starting at 1")
    parser.add_argument("--json", action="store_true")
    url = FINDER
    try:
        args = parser.parse_args(argv)
        term = " ".join(args.keyword.split())
        if not any(c.isalnum() for c in term) or re.search(r"[%_*?<>\[\]#]", term):
            raise Invalid("Enter a plain club name fragment without wildcards")
        if not 1 <= args.page <= 100:
            raise Invalid("Expected page 1 to 100")
        url = API + "?" + urlencode(dict(keyword=term, kidsport="true", page=args.page, count=LIMIT))
        data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000, same_page=True))
        rows, skipped, total, more = parse(data, term, args.page)
        m = provenance(url, OWNER, licence=RIGHTS)
        m.update(total=total, returned=len(rows), page=args.page, page_size=LIMIT, finder=FINDER,
                 next_page=args.page + 1 if more else None, paging_complete=not more,
                 partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, note=NOTE)
        if not total and args.page == 1:
            m["note"] += " No clubs listed for this search. Current participation unknown."
        elif not rows:
            return error_envelope(6 if skipped else 2, "No verifiable clubs on this page" if skipped
                                  else "Page beyond the end of the search", m)
        return result_envelope(rows, m)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify KidSport search: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(OWNER, FINDER, "retrieved", m["retrieved_at"])
        print("Page", m["page"], "returned", m["returned"], "of", m["total"], "matches.", m["note"])
        if m["next_page"]:
            print("More matches. Use --page", m["next_page"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(r["name"], r["kidsport"], " / ".join(r["sports"]) or "Unknown sport",
                  r["season"] or "Unknown season", r["suburb"] or "Unknown suburb",
                  r["local_government"] or "Unknown local government", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
