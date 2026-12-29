#!/usr/bin/env python3
"""Read one district from Queensland's 2024 state general election."""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Electoral Commission of Queensland"
LICENCE = "© Electoral Commission of Queensland. All rights reserved."
HOST = "resultsdata.elections.qld.gov.au"
BASE = "https://" + HOST + "/SGE2024-"
DECLARATIONS = BASE + "declared_candidates.json"
POLL = "2024-10-26"
DISTRICTS = 93
NOTE = ("2024 state general election only. Counts in votes. Final figures are for the last two "
        "candidates after preferences. Declaration and ballot names can differ.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def key(name):
    return "".join(name.lower().split())


def declaration(source, district):
    rows = source["declaredCandidates"]
    if (len(rows) != DISTRICTS or len({r["electorateStub"] for r in rows}) != DISTRICTS
            or any(r["electionStub"] != "SGE2024" or r["contest"] != "state"
                   or r["numElectedCandidates"] != 1 or r["pollingDate"] != POLL + "T00:00:00.000Z"
                   or not re.fullmatch("[a-z]+", r["electorateStub"]) for r in rows)):
        raise ValueError("Incomplete or unexpected Queensland district declarations")
    for row in rows:
        if row["electorateStub"] == district:
            return row
    raise InputError("Unknown 2024 Queensland district. Use the full electoral district name")


def votes(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid vote count")
    return value


def name(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or invalid name")
    return value


def timestamp(text):
    stamp = datetime.fromisoformat(text)
    if stamp.utcoffset() != timedelta(hours=10) or not POLL <= stamp.date().isoformat() <= "2024-12-31":
        raise ValueError("Unexpected update time for the 2024 count")
    return stamp


def parse(dec, primary, pref):
    district = name(pref["electorateName"])
    if (key(district) != dec["electorateStub"] or pref["countround"] != 4
            or pref["contest"] != "state" or primary["contest"] != "state"):
        raise ValueError("Unexpected district, contest or count round")
    declared = datetime.strptime(dec["declarationDate"], "%d %b %Y").date().isoformat()
    if not POLL <= declared <= "2024-12-31":
        raise ValueError("Unexpected declaration date")
    formal, informal = votes(primary["formalVotes"]), votes(primary["informalVotes"])
    exhausted = votes(pref["totalExhausted"])
    remaining = votes(pref["votesRemainingInCount"])
    if (not formal or formal + informal != votes(primary["totalVotes"])
            or formal != remaining + exhausted or any(votes(pref[k]) != formal
            for k in ("totalPrimary", "totalFormalVotes", "totalVotes"))):
        raise ValueError("Inconsistent vote totals")
    ballot = {}
    for c in primary["candidates"]:
        order = votes(c["ballotOrderNumber"])
        if order in ballot or not isinstance(c["party"], str):
            raise ValueError("Repeated ballot position or invalid party")
        ballot[order] = dict(position=order, ballot_name=name(c["ballotName"]), party=c["party"] or None,
                             first_preferences=votes(c["count"]), final_votes=None)
    if (len(ballot) < 2 or set(ballot) != set(range(1, len(ballot) + 1))
            or sum(r["first_preferences"] for r in ballot.values()) != formal):
        raise ValueError("Incomplete first preferences")
    # The preference file independently identifies the district and repeats the primary count.
    for candidates, final in ((pref["preferenceDistributionDetails"]["primary"], False),
                              (pref["candidates"], True)):
        seen = set()
        for c in candidates:
            position = votes(c["ballotOrderNumber"])
            row = ballot[position]
            if (position in seen or c["ballotName"] != row["ballot_name"]
                    or c["party"] != (row["party"] or "")):
                raise ValueError("Ballot fields disagree across counts")
            seen.add(position)
            if final:
                row["final_votes"] = votes(c["count"])
            elif votes(c["primary"]) != row["first_preferences"]:
                raise ValueError("Different first preference counts")
        if len(seen) != (2 if final else len(ballot)):
            raise ValueError("Missing candidates")
    winner = votes(dec["declaredCandidateBallotOrder"])
    finalists = [r for r in ballot.values() if r["final_votes"] is not None]
    if (sum(r["final_votes"] for r in finalists) != remaining
            or ballot[winner]["final_votes"] != max(r["final_votes"] for r in finalists)
            or name(dec["declaredCandidateParty"]) != (ballot[winner]["party"] or "Independent")):
        raise ValueError("Declaration and final counts disagree")
    return dict(district=district, polling_date=POLL, declared_on=declared,
                declared_winner=name(dec["declaredCandidate"]), declared_party=dec["declaredCandidateParty"],
                winner_position=winner, formal=formal, informal=informal, total=formal + informal,
                exhausted=exhausted, candidates=[ballot[i] for i in sorted(ballot)])


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("district")
    parser.add_argument("--json", action="store_true")
    urls = []

    def fetch(url):
        urls.append(url)
        return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=300_000, same_page=True))

    try:
        stub = key(parser.parse_args(argv).district)
        if not re.fullmatch("[a-z]+", stub):
            raise InputError("Supply the district name")
        dec = declaration(fetch(DECLARATIONS), stub)
        primary = fetch(f"{BASE}primary-count-district-{stub}.json")
        pref = fetch(f"{BASE}preference-count-district-{stub}.json")
        row = parse(dec, primary, pref)
        latest = max(timestamp(primary["lastUpdated"]), timestamp(pref["lastUpdated"]))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(urls[-1] if urls else DECLARATIONS, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    meta = provenance(urls[-1], OWNER, licence=LICENCE, latest_data=latest.isoformat())
    meta.update(source_urls=urls, first_preferences_updated=primary["lastUpdated"],
                final_updated=pref["lastUpdated"], timezone="Australia/Brisbane", districts=DISTRICTS,
                total=1, returned=1, paging_complete=True, note=NOTE)
    return result_envelope([row], meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta, row = data["meta"], data["results"][0]
        print(f"{LICENCE} | {NOTE}")
        print(f"{row['district']} | polled {POLL} | declared {row['declared_on']}: "
              f"#{row['winner_position']} {row['declared_winner']} ({row['declared_party']})")
        print(f"Formal {row['formal']} | informal {row['informal']} | total {row['total']} | exhausted {row['exhausted']}")
        for c in row["candidates"]:
            final = c["final_votes"] if c["final_votes"] is not None else "not a finalist"
            print(f"#{c['position']} {c['ballot_name']} | {c['party'] or 'party blank'} | "
                  f"first {c['first_preferences']} | final {final}")
        print(f"Latest count update {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(*meta["source_urls"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
