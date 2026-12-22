#!/usr/bin/env python3
"""Query official New Zealand election results and finance publications."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))
import nzfetch  # noqa: E402
from election_results import (  # noqa: E402
    candidate_matches,
    normalise_name,
    parse_document_links,
    parse_overall_results,
    parse_turnout,
    parse_winning_candidates,
)
from political_finance import (  # noqa: E402
    UsageError,
    filter_party,
    finance_source,
    parse_annual_aggregates,
    parse_expense_aggregates,
    parse_reporting_rules,
)
import results_pages as pages  # noqa: E402
from result_contract import result_envelope, utc_now  # noqa: E402

ALLOWED = {"elections.nz", "www.elections.nz", "electionresults.govt.nz", "www.electionresults.govt.nz", "archive.electionresults.govt.nz"}
WARNINGS = ["Only Electoral Commission results are authoritative.", "Finance records retain their reporting-period and disclosure-threshold context.", "Do not derive voter-level profiles or political persuasion."]
# Past general-election results moved to the Commission's archive host in late
# 2026 (its 2008/2020/2023 election pages now link "Official Result" there);
# the original results host answers HTTP 404 for the 2023 exports. Try the
# archive first and the original host only when the archive has no such file.
RESULT_HOSTS = ("https://archive.electionresults.govt.nz", "https://electionresults.govt.nz")
# Only 2017, 2020, and 2023 publish /statistics/csv/{overall-results-summary,
# party-votes-and-turnout-by-electorate,winning-electorate-candidates}.csv.
# Earlier 2005-2014 archives use the legacy e9 layout and answer HTTP 404 here.
SUPPORTED_RESULT_YEARS = {2017, 2020, 2023}


# 2026 results are HTML pages. The detailed CSV files, including turnout, are due
# "by Friday 29 January" (2027) according to the results site.
PAGE_RESULT_YEARS = {2026}
MAX_ELECTORATES = 5


class ResultsBlocked(Exception):
    """The 2026 results site refused or challenged the request; it is not bypassed."""

    def __init__(self, url: str) -> None:
        super().__init__(
            f"the Electoral Commission's 2026 results site blocked this request, so no results were read. This tool does not get around "
            f"the site's access check. Open {url} in a browser, or try again later from a New Zealand connection."
        )
        self.url = url


class NotPublished(Exception):
    """The figure is not on the 2026 results pages this skill reads."""


class ExportNotFound(Exception):
    """Every official location answered HTTP 404: the export is gone, not a transient outage."""

    def __init__(self, urls: list[str]) -> None:
        super().__init__("official results export not found (HTTP 404) at " + ", ".join(urls))
        self.urls = urls


def fetch_results_export(year: int, filename: str) -> tuple[str, str]:
    tried: list[str] = []
    for host in RESULT_HOSTS:
        url = f"{host}/electionresults_{year}/statistics/csv/{filename}"
        try:
            return url, nzfetch.fetch_text(url, timeout=30, allowed_hosts=ALLOWED)
        except nzfetch.Blocked:
            raise  # a block or rate limit is not evidence the file moved
        except nzfetch.FetchError as exc:
            if not str(exc).startswith("HTTP 404 "):
                raise
            tried.append(url)
    raise ExportNotFound(tried)


def fetch_page(url: str) -> str:
    try:
        return nzfetch.fetch_text(url, timeout=30, allowed_hosts=ALLOWED)
    except nzfetch.RateLimited:
        raise
    except nzfetch.Blocked as exc:
        raise ResultsBlocked(url) from exc


def results_2026(args: argparse.Namespace, retrieved_at: str) -> tuple[list[dict[str, object]], str, dict[str, object], list[str]]:
    """Answer a results command from the 2026 pages: (rows, source URL, page status, notes)."""
    url = {"candidate": pages.CANDIDATES_URL, "electorate": pages.STATUS_URL}.get(args.command, pages.OVERALL_URL)
    notes = ["The Commission declares the official count by notice in the NZ Gazette; these are the figures on its results site."]
    try:
        if args.command == "turnout":
            raise NotPublished("The 2026 results pages this skill reads do not give turnout. The Electoral Commission said its detailed files were due by "
                               "29 January 2027; check electionresults.govt.nz. This skill has not checked for them.")
        html = fetch_page(url)
        if args.command in {"results", "party-vote"}:
            return pages.parse_overall(html, url, retrieved_at), url, pages.page_status(html), notes
        if args.command == "candidate":
            found = [row for row in pages.parse_successful_candidates(html, url, retrieved_at) if candidate_matches(str(row["candidate"]), args.name)]
            notes.append("Only successful candidates are listed. Use 'electorate NAME' for every candidate's votes there.")
            return found, url, pages.page_status(html), notes
        links = pages.parse_electorate_links(html)
        wanted = normalise_name(args.name).removesuffix(" electorate")
        if not wanted or wanted == "electorate":
            raise UsageError("give an electorate name")
        names = [name for name in links if normalise_name(name) == wanted] or [name for name in links if wanted in normalise_name(name)]
        if not names:
            raise UsageError(f"no 2026 electorate matches {args.name!r}; the names are: {', '.join(links)}")
        if len(names) > MAX_ELECTORATES:
            raise UsageError(f"{args.name!r} matches {len(names)} electorates; give a fuller name: {', '.join(names)}")
        found = []
        winners = {row["electorate"]: row for row in pages.parse_successful_candidates(fetch_page(pages.CANDIDATES_URL), pages.CANDIDATES_URL, retrieved_at)}
        if len(names) > args.limit:
            notes.append(f"Showing {args.limit} of {len(names)} matching electorates; raise --limit for the rest.")
        for name in names[: args.limit]:
            record = pages.parse_electorate(fetch_page(links[name]), name, links[name], retrieved_at)
            winner = winners.get(name)
            if winner is None or winner["candidate"] != record["winning_candidate"]["candidate"]:
                raise ValueError(f"2026 pages disagree about who won {name}")
            record["winning_candidate"]["party"] = winner["party"]
            found.append(record)
        notes.append("The results pages do not give losing candidates' parties or turnout.")
        return found, url, pages.page_status(html), notes
    except pages.ChallengePage as exc:
        raise ResultsBlocked(url) from exc


def print_2026(command: str, data: list[dict[str, object]], notes: list[str]) -> None:
    for row in data:
        if command == "electorate":
            winner = row["winning_candidate"]
            print(f"{row['electorate']}: {winner['candidate']} ({winner['party']}), {winner['valid_votes']:,} votes, majority {winner['majority']:,}")
            for title, key, name in (("Candidate votes", "candidates", "candidate"), ("Party votes", "party_votes", "party")):
                print(f"  {title}: " + "; ".join(f"{item[name]} {item['votes']:,}" for item in row[key]))
        elif command == "candidate":
            print(f"{row['candidate']} | {row['party']} | {row['seat']}")
        else:
            print(f"{row['party']}: {row['party_votes']:,} party votes ({row['party_vote_percentage']}%), {row['electorate_seats']} electorate + {row['list_seats']} list = {row['total_seats']} seats")
    if not data: print("No matching records in this official publication.")
    for note in notes: print(f"Note: {note}")


def build_parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    for name in ("results", "party-vote", "turnout"):
        child = commands.add_parser(name); child.add_argument("--year", type=int, required=True); child.add_argument("--limit", type=int, default=100); child.add_argument("--json", action="store_true")
    for name, pos in (("electorate", "name"), ("candidate", "name")):
        child = commands.add_parser(name); child.add_argument(pos); child.add_argument("--year", type=int, required=True); child.add_argument("--limit", type=int, default=100); child.add_argument("--json", action="store_true")
    donations = commands.add_parser("donations"); donations.add_argument("--party", required=True); donations.add_argument("--limit", type=int, default=100); donations.add_argument("--json", action="store_true")
    expenses = commands.add_parser("expenses"); expenses.add_argument("--candidate", required=True); expenses.add_argument("--limit", type=int, default=100); expenses.add_argument("--json", action="store_true")
    finance = commands.add_parser("finance-aggregates", help="Commission-published party aggregate totals only")
    finance.add_argument("party", nargs="?", help="optional published party-name filter")
    finance.add_argument("--kind", choices=("annual", "expenses"), default="annual")
    finance.add_argument("--year", type=int, required=True)
    finance.add_argument("--limit", type=int, default=100)
    finance.add_argument("--json", action="store_true")
    rules = commands.add_parser("finance-rules", help="source-wording reporting rules, not legal advice")
    rules.add_argument("topic", nargs="?", help="optional text filter")
    rules.add_argument("--kind", choices=("annual", "expenses"), default="annual")
    rules.add_argument("--year", type=int, required=True)
    rules.add_argument("--limit", type=int, default=100)
    rules.add_argument("--json", action="store_true")
    return root


def main() -> int:
    args = build_parser().parse_args(); retrieved_at = utc_now(); warnings = WARNINGS
    try:
        if not 1 <= args.limit <= 100: raise UsageError("--limit must be between 1 and 100")
        if args.command in {"finance-aggregates", "finance-rules"}:
            source_url = finance_source(args.kind, args.year)
            html = nzfetch.fetch_text(source_url, timeout=20, allowed_hosts=ALLOWED)
            if args.command == "finance-rules":
                rows = parse_reporting_rules(html, source_url, retrieved_at, args.year)
                if args.topic:
                    needle = args.topic.casefold()
                    rows = [row for row in rows if needle in str(row["evidence_text"]).casefold()]
                data = rows[:args.limit]
            else:
                parser = parse_annual_aggregates if args.kind == "annual" else parse_expense_aggregates
                data = filter_party(parser(html, source_url, retrieved_at, args.year), args.party)[:args.limit]
            freshness = "official Commission-published finance page observed at retrieval time"
        elif getattr(args, "year", None) in PAGE_RESULT_YEARS:
            rows, source_url, status, notes = results_2026(args, retrieved_at)
            warnings = notes + ([status["update_note"]] if status["update_note"] else []) + WARNINGS
            if status["result_status"] != "official": warnings.insert(0, "PRELIMINARY: this is not the official count.")
            if len(rows) > args.limit: warnings.insert(0, f"Showing {args.limit} of {len(rows)} records; raise --limit for the rest.")
            data = [{key: value for key, value in row.items() if value is not None or key in {"turnout", "category", "electorate"}} for row in rows[:args.limit]]
            freshness = f"{status['result_status']} 2026 general-election result. {status['update_note'] or 'The page gives no update date.'}"
        elif hasattr(args, "year"):
            if args.year not in SUPPORTED_RESULT_YEARS: raise UsageError("unsupported general-election year; supported years are 2017, 2020, 2023 and 2026 (2005-2014 use legacy e9 archive exports)")
            filename = "overall-results-summary.csv" if args.command in {"results", "party-vote"} else "party-votes-and-turnout-by-electorate.csv"
            if args.command == "candidate": filename = "winning-electorate-candidates.csv"
            source_url, text = fetch_results_export(args.year, filename)
            if args.command in {"results", "party-vote"}:
                rows = parse_overall_results(text, source_url, retrieved_at)
            elif args.command in {"turnout", "electorate"}:
                rows = parse_turnout(text, source_url, retrieved_at)
            else:
                rows = parse_winning_candidates(text, source_url, retrieved_at)
            if args.command == "electorate":
                wanted = normalise_name(args.name).removesuffix(" electorate")
                rows = [row for row in rows if wanted and wanted in normalise_name(str(row["electorate"]))]
                if not rows:
                    raise UsageError(f"no {args.year} electorate matches {args.name!r}; names and boundaries change between elections")
                winner_url, winner_text = fetch_results_export(args.year, "winning-electorate-candidates.csv")
                winners = parse_winning_candidates(winner_text, winner_url, retrieved_at)
                data = [
                    {"electorate": row["electorate"], "turnout": row, "winning_candidate": next((winner for winner in winners if winner["electorate"] == row["electorate"]), None)}
                    for row in rows
                ][:args.limit]
            elif args.command == "candidate":
                rows = [row for row in rows if candidate_matches(str(row["candidate"]), args.name)]
                data = rows[:args.limit]
            elif args.command == "party-vote":
                data = [{key: row[key] for key in ("party", "category", "party_votes", "party_vote_percentage", "list_seats", "electorate_seats", "total_seats", "source_url", "retrieved_at", "result_status")} for row in rows[:args.limit]]
            else:
                data = rows[:args.limit]
            freshness = f"official final {args.year} general-election publication"
        else:
            if args.command == "expenses":
                source_url = "https://elections.nz/democracy-in-nz/historical-events/2023-general-election/candidate-expenses-donations-and-loans"
                query = args.candidate
            else:
                source_url = "https://elections.nz/democracy-in-nz/political-parties-in-new-zealand/donations-exceeding-20000"
                query = args.party
            html = nzfetch.fetch_text(source_url, timeout=30, allowed_hosts=ALLOWED)
            data = parse_document_links(html, source_url, retrieved_at, query)[:args.limit]
            freshness = "official finance publication; reporting period varies by document"
        envelope = result_envelope(ok=True, source_name="New Zealand Electoral Commission", source_url=source_url, retrieved_at=retrieved_at, freshness=freshness, query=vars(args), data=data, warnings=warnings, blocked=False)
        if args.json: print(json.dumps(envelope, ensure_ascii=False, indent=2, allow_nan=False))
        elif getattr(args, "year", None) in PAGE_RESULT_YEARS and not args.command.startswith("finance"):
            print_2026(args.command, data, warnings)
        else:
            for row in data: print(" | ".join(str(value) for key, value in row.items() if key not in {"retrieved_at", "context"})[:1000])
            if not data: print("No matching records in this official publication.")
        return 0
    except ResultsBlocked as exc:
        print(json.dumps({"error":"blocked","url":exc.url,"message":str(exc)}, allow_nan=False), file=sys.stderr); return 4
    except NotPublished as exc:
        print(json.dumps({"error":"not_available","message":str(exc)}, allow_nan=False), file=sys.stderr); return 7
    except ExportNotFound as exc:
        # Permanent source drift, not an outage: exit 6 so callers and smokes cannot read it as transient.
        print(json.dumps({"error":"export_not_found","http_status":404,"tried_urls":exc.urls,"message":str(exc)}, allow_nan=False), file=sys.stderr); return 6
    except nzfetch.RateLimited as exc:
        print(json.dumps({"error":"rate_limited","retry_after":exc.retry_after,"message":str(exc)}, allow_nan=False), file=sys.stderr); return 4
    except UsageError as exc:
        print(json.dumps({"error":"invalid_input_or_source_schema","message":str(exc)}, allow_nan=False), file=sys.stderr); return 2
    except ValueError as exc:
        print(json.dumps({"error":"invalid_input_or_source_schema","message":str(exc)}, allow_nan=False), file=sys.stderr); return 6
    except nzfetch.Blocked as exc: print(json.dumps({"error":"blocked","message":str(exc)}, allow_nan=False), file=sys.stderr); return 4
    except nzfetch.FetchError as exc: print(json.dumps({"error":"source_unavailable","message":str(exc)}, allow_nan=False), file=sys.stderr); return 5


if __name__ == "__main__": raise SystemExit(main())
