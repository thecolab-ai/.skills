#!/usr/bin/env python3
"""List New Zealand MPs as elected at the 2026 General Election, by name, party or electorate."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))

import nzfetch  # noqa: E402
from elected_members import SOURCE, ChallengePage, find_electorate, find_party, matches_member_name, parse_members  # noqa: E402
from result_contract import result_envelope, utc_now  # noqa: E402

HOSTS = {"www.electionresults.govt.nz"}
AS_ELECTED = "These are MPs as elected on 7 November 2026. Later resignations, by-elections and list replacements are not shown."
UNAVAILABLE = {
    "portfolio": "portfolio lookup is unavailable here: the elected-members list has no roles. Use the nz-ministers skill: portfolio NAME.",
    "committee": "committee membership is unavailable: Parliament's member pages are behind a bot wall, and its open select-committee feed lists no members.",
}
CONTACT_NOTE = "Email addresses, roles and committee membership are unavailable: Parliament's member pages are behind a bot wall."
BLOCKED = f"the Electoral Commission's results site blocked this request, so no MPs were read. This tool does not get around the site's access check. Open {SOURCE} in a browser, or try again later from a New Zealand connection."


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    child = commands.add_parser("list", help="every MP as elected"); child.add_argument("--limit", type=int, default=200); child.add_argument("--json", action="store_true")
    for command, positional, summary in (
        ("mp", "name", "find an MP by name"), ("electorate", "name", "who won an electorate"), ("party", "name", "a party's MPs"),
        ("portfolio", "query", "unavailable: use nz-ministers"), ("committee", "name", "unavailable: no open source"),
    ):
        child = commands.add_parser(command, help=summary); child.add_argument(positional); child.add_argument("--limit", type=int, default=200); child.add_argument("--json", action="store_true")
    return parser


def fail(code, error, message, **extra):
    print(json.dumps({"error": error, "message": message, **extra}, ensure_ascii=False), file=sys.stderr)
    return code


def main():
    args = build_parser().parse_args()
    if not 1 <= args.limit <= 200:
        return fail(2, "invalid_input", "--limit must be between 1 and 200")
    if args.command in UNAVAILABLE:
        return fail(7, "unavailable", UNAVAILABLE[args.command])
    at = utc_now()
    try:
        rows, updated = parse_members(nzfetch.fetch_text(SOURCE, timeout=30, allowed_hosts=HOSTS), at)
        notes = [AS_ELECTED, updated]
        if args.command == "party":
            rows = find_party(rows, args.name) or fail_unknown("party", args.name, sorted({row["party"] for row in rows}))
        elif args.command == "electorate":
            rows = find_electorate(rows, args.name) or fail_unknown("electorate", args.name, [])
        elif args.command == "mp":
            rows = [{**row, "current_roles": None, "official_parliament_emails": None} for row in rows if matches_member_name(row["name"], args.name)]
            notes.append(CONTACT_NOTE)
            if not rows: notes.append("No match on this list does not mean the person is not an MP now, or never was.")
        data = rows[:args.limit]
        if len(data) < len(rows): notes.insert(0, f"Showing {len(data)} of {len(rows)} MPs; raise --limit for the rest.")
        envelope = result_envelope(ok=True, source_name="New Zealand Electoral Commission, 2026 successful candidates", source_url=SOURCE, retrieved_at=at, freshness=f"as elected; {updated}", query=vars(args), data=data, warnings=notes, blocked=False)
        envelope.update(total=len(rows), complete=len(data) == len(rows))
        if args.json: print(json.dumps(envelope, indent=2, ensure_ascii=False))
        else:
            print("\n".join(f"Note: {note}" for note in notes))
            for row in data: print(f"{row['name']} | {row['party']} | {row['electorate']} | as elected")
        return 0
    except LookupError as exc: return fail(2, "invalid_input", str(exc.args[0]))
    except nzfetch.RateLimited as exc: return fail(4, "rate_limited", str(exc), retry_after=exc.retry_after)
    except (nzfetch.Blocked, ChallengePage): return fail(4, "blocked", BLOCKED, url=SOURCE)
    except nzfetch.FetchError as exc: return fail(5, "source_unavailable", str(exc))
    except ValueError as exc: return fail(6, "source_schema_failure", str(exc))


def fail_unknown(kind, value, choices):
    raise LookupError(f"no {kind} matching {value!r} in the 2026 results" + (f"; parties with MPs are {'; '.join(choices)}" if choices else ""))


if __name__ == "__main__": raise SystemExit(main())
