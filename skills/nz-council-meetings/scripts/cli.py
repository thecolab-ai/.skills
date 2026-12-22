#!/usr/bin/env python3
"""List New Zealand council meetings, papers and agenda items from InfoCouncil sites."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time as clock
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode, urlsplit

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

import infocouncil as ic  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

COUNCILS = {
    "bay-of-plenty": ("Bay of Plenty Regional Council", "infocouncil.boprc.govt.nz", ("boprc", "toi moana")),
    "carterton": ("Carterton District Council", "carterton.infocouncil.biz", ()),
    "central-otago": ("Central Otago District Council", "centralotago.infocouncil.biz", ("codc",)),
    "christchurch": ("Christchurch City Council", "christchurch.infocouncil.biz", ("ccc",)),
    "dunedin": ("Dunedin City Council", "infocouncil.dunedin.govt.nz", ("dcc",)),
    "far-north": ("Far North District Council", "infocouncil.fndc.govt.nz", ("fndc",)),
    "hastings": ("Hastings District Council", "hastings.infocouncil.biz", ()),
    "horowhenua": ("Horowhenua District Council", "horowhenua.infocouncil.biz", ()),
    "hutt-city": ("Hutt City Council", "huttcity.infocouncil.biz", ("lower hutt", "hutt")),
    "napier": ("Napier City Council", "napier.infocouncil.biz", ()),
    "northland": ("Northland Regional Council", "northland.infocouncil.biz", ("nrc",)),
    "palmerston-north": ("Palmerston North City Council", "palmerstonnorth.infocouncil.biz", ("pncc",)),
    "southland": ("Southland District Council", "southland.infocouncil.biz", ()),
    "tararua": ("Tararua District Council", "tararua.infocouncil.biz", ()),
    "taupo": ("Taupō District Council", "taupo.infocouncil.biz", ()),
    "tauranga": ("Tauranga City Council", "infocouncil.tauranga.govt.nz", ("tcc",)),
    "waimate": ("Waimate District Council", "waimate.infocouncil.biz", ()),
    "wairoa": ("Wairoa District Council", "wairoa.infocouncil.biz", ()),
    "western-bay-of-plenty": ("Western Bay of Plenty District Council", "westernbayofplenty.infocouncil.biz", ("wbopdc", "western bay")),
}
NOT_COVERED = {
    "auckland": "Auckland Council has left InfoCouncil; its papers are now in an app at https://aucklandcouncil.resolve.red/portal/ that this skill does not read",
}
PLATFORM = "InfoCouncil"
PAUSE_SECONDS = 0.3
LISTING_NOTE = (
    "InfoCouncil lists a meeting once its papers are published, usually only days ahead. "
    "A gap does not show that no meeting is planned, or that one was cancelled."
)
SUMMER_NOTE = "Most councils do not meet over the December-January break. That gap is normal and is not a cancellation."


class CliError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CliError(2, message)


# --- fetching --------------------------------------------------------------------

class Fetcher:
    """Sequential requests; stops asking a site family that has rate-limited us."""

    def __init__(self, timeout: float):
        self.timeout = timeout
        self.limited: dict[str, str | None] = {}
        self.requests = 0

    def get(self, url: str, form: dict[str, str] | None = None) -> str:
        host = urlsplit(url).hostname or ""
        family = "infocouncil.biz" if host.endswith(".infocouncil.biz") else host
        if family in self.limited:
            raise CliError(4, "not requested: the site had already rate-limited this run", self.limited[family])
        if self.requests:
            clock.sleep(PAUSE_SECONDS)
        self.requests += 1
        options: dict[str, Any] = {"timeout": self.timeout, "expect_json": False}
        if form is not None:
            options.update(
                data=urlencode(form).encode(), method="POST",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        try:
            body, _, final_url = nzfetch.fetch_bytes(url, **options)
        except nzfetch.RateLimited as exc:
            self.limited[family] = exc.retry_after
            raise CliError(4, "network error: rate-limited by the site", exc.retry_after) from exc
        except nzfetch.Blocked as exc:
            raise CliError(4, f"network error: blocked by the site: {exc}") from exc
        except nzfetch.FetchError as exc:
            raise CliError(5, f"network error: {exc}") from exc
        if (urlsplit(final_url).hostname or "") != host:
            raise CliError(6, f"{host} now redirects to {urlsplit(final_url).hostname}; the council may have changed platform")
        try:
            return body.decode("utf-8-sig")
        except UnicodeDecodeError:
            return body.decode("cp1252", "replace")


def now_nz() -> datetime:
    return datetime.now(ic.NZ)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def read_council(fetcher: Fetcher, slug: str, start: date | None, end: date | None) -> dict[str, Any]:
    """Read the yearly lists that cover the dates. With no dates, read the newest list that holds a meeting."""
    name, host, _ = COUNCILS[slug]
    base = f"https://{host}/"
    page = fetcher.get(base)
    first = ic.parse_listing(page, base)
    lists = {first["year"]: first}
    if start is None:
        wanted = [first["year"]] if first["meetings"] else sorted((y for y in first["years"] if y <= first["year"]), reverse=True)[:2]
        missing: list[int] = []
    else:
        last = end.year if end else max(first["years"] + [start.year])
        span = range(start.year, last + 1)
        wanted = [year for year in span if year in first["years"]]
        missing = [year for year in span if year not in first["years"]]
    for year in wanted:
        if year not in lists:
            other = ic.parse_listing(fetcher.get(base, ic.year_form(page, year)), base)
            if other["year"] != year:
                raise ic.LayoutError(f"asked for {year} but the site returned {other['year']}")
            lists[year] = other
    stamp = utc_now()
    now = now_nz()
    meetings = []
    for year in wanted:
        for meeting in lists[year]["meetings"]:
            day = date.fromisoformat(meeting["date"])
            if (start and day < start) or (end and day > end):
                continue
            if not meeting["status"]:
                if meeting["start"]:
                    meeting["status"] = "upcoming" if datetime.fromisoformat(meeting["start"]) > now else "past"
                else:
                    meeting["status"] = "today" if day == now.date() else "upcoming" if day > now.date() else "past"
            meetings.append({
                "council": slug, "council_name": name, **meeting,
                "livestream_page": first["livestream_page"],
                "source_url": base, "publisher": name, "retrieved_at": stamp,
            })
    # The newest date only means something when the newest list was one of those read.
    newest = max((m["date"] for m in first["meetings"]), default=None)
    return {
        "council": slug, "council_name": name, "source_url": base, "layout": first["layout"],
        "years_read": sorted(wanted), "years_not_listed": missing, "newest_meeting": newest,
        "history_from": min(first["years"]), "committees": sorted({c for item in lists.values() for c in item["committees"]}),
        "livestream_page": first["livestream_page"], "retrieved_at": stamp, "meetings": meetings,
    }


def quiet_days(newest: str, today: date) -> int:
    """Days since the newest meeting, not counting the summer break (20 Dec to 10 Feb)."""
    until = today
    if (today.month, today.day) >= (12, 20):
        until = date(today.year, 12, 20)
    elif (today.month, today.day) <= (2, 10):
        until = date(today.year - 1, 12, 20)
    return max(0, (until - date.fromisoformat(newest)).days)


def failure(slug: str, exc: Exception) -> dict[str, Any]:
    code = exc.code if isinstance(exc, CliError) else 6
    message = str(exc) if isinstance(exc, CliError) else f"page layout changed: {exc}"
    record = {
        "council": slug, "council_name": COUNCILS[slug][0], "source_url": f"https://{COUNCILS[slug][1]}/",
        "code": code, "message": message,
    }
    if isinstance(exc, CliError) and exc.retry_after is not None:
        record["retry_after"] = exc.retry_after
    return record


def read_councils(fetcher: Fetcher, slugs: list[str], start: date | None, end: date | None):
    checked, failed = [], []
    for slug in slugs:
        try:
            checked.append(read_council(fetcher, slug, start, end))
        except (CliError, ic.LayoutError) as exc:
            failed.append(failure(slug, exc))
    return checked, failed


def raise_if_all_failed(checked: list[dict[str, Any]], failed: list[dict[str, Any]]) -> None:
    if checked or not failed:
        return
    codes = {item["code"] for item in failed}
    raise CliError(
        codes.pop() if len(codes) == 1 else 5,
        "no council could be read. " + "; ".join(f"{item['council_name']}: {item['message']}" for item in failed),
        next((item["retry_after"] for item in failed if "retry_after" in item), None),
    )


# --- arguments -------------------------------------------------------------------

def council_slugs(values: list[str] | None) -> list[str]:
    if not values:
        return list(COUNCILS)
    names: dict[str, str] = {}
    for slug, (name, _, aliases) in COUNCILS.items():
        folded = ic.fold(name)
        short = folded.removesuffix(" council")
        plain = short
        for kind in (" city", " district", " regional"):
            plain = plain.removesuffix(kind)
        for key in (slug, slug.replace("-", " "), folded, short, plain, *aliases):
            names[key] = slug
    chosen = []
    for value in values:
        key = ic.fold(value)
        if key.removesuffix(" council") in NOT_COVERED:
            raise CliError(7, NOT_COVERED[key.removesuffix(" council")])
        if key not in names:
            raise CliError(2, f"council {value!r} is not covered. Covered: {', '.join(COUNCILS)}")
        if names[key] not in chosen:
            chosen.append(names[key])
    return chosen


def iso_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("dates must be YYYY-MM-DD") from exc


def bounded(low: float, high: float, kind: type):
    def parse(value: str):
        try:
            number = kind(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"must be between {low} and {high}") from exc
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"must be between {low} and {high}")
        return number
    return parse


def date_range(args: argparse.Namespace) -> tuple[date, date | None]:
    today = now_nz().date()
    start = args.start or (min(today, args.end) if args.end else today) - timedelta(days=30)
    end = args.end
    if end and end < start:
        raise CliError(2, "--to is before --from")
    if (end or max(today, start)).year - start.year > 2:
        raise CliError(2, "the date range can cover at most three calendar years; split it into smaller ranges")
    return start, end


def in_summer(start: date, end: date | None) -> bool:
    end = end or max(start, now_nz().date())
    day = start
    while day <= end:
        if day.month == 1 or (day.month == 12 and day.day >= 15):
            return True
        day += timedelta(days=1)
    return False


# --- commands --------------------------------------------------------------------

def gather(args: argparse.Namespace):
    """Shared by meetings and search: read, filter by committee, order and describe what was checked."""
    slugs = council_slugs(args.council)
    start, end = date_range(args)
    fetcher = Fetcher(args.timeout)
    checked, failed = read_councils(fetcher, slugs, start, end)
    raise_if_all_failed(checked, failed)
    warnings = [LISTING_NOTE]
    meetings = [meeting for item in checked for meeting in item["meetings"]]
    if args.committee:
        wanted = ic.fold(args.committee)
        if not wanted:
            raise CliError(2, "--committee is empty")
        known = {c for item in checked for c in item["committees"]} | {m["committee"] for m in meetings}
        if not any(wanted in ic.fold(name) for name in known):
            hint = f" Its committees include: {'; '.join(sorted(known)[:40])}" if len(slugs) == 1 else ""
            unread = f" Not checked: {', '.join(f['council_name'] for f in failed)}." if failed else ""
            raise CliError(2, f"no committee name contains {args.committee!r} at the councils read.{unread}{hint}")
        meetings = [m for m in meetings if wanted in ic.fold(m["committee"])]
    if in_summer(start, end):
        warnings.append(SUMMER_NOTE)
    today = now_nz().date()
    for item in checked:
        if item["years_not_listed"]:
            years = ", ".join(map(str, item["years_not_listed"]))
            warnings.append(f"{item['council_name']}: the site has no list for {years} (its history starts in {item['history_from']}).")
        if item["newest_meeting"] and quiet_days(item["newest_meeting"], today) > 45:
            warnings.append(
                f"{item['council_name']}: its newest listed meeting is {item['newest_meeting']}. "
                "Newer papers may be published somewhere else; check the council's website."
            )
    if failed:
        warnings.append("Not checked: " + "; ".join(f"{f['council_name']} ({f['message']})" for f in failed))
    ascending = start >= today
    meetings.sort(key=lambda m: (m["date"], m["start"] or ""), reverse=not ascending)
    scope = {
        "from": start.isoformat(), "to": end.isoformat() if end else None,
        "order": "soonest first" if ascending else "newest first",
        "checked": [{k: item[k] for k in ("council", "council_name", "source_url", "years_read", "years_not_listed", "newest_meeting")} for item in checked],
        "failed": failed,
        "complete": not failed and not any(item["years_not_listed"] for item in checked),
        "warnings": warnings,
    }
    return fetcher, checked, meetings, scope


def base_meta(checked: list[dict[str, Any]], slugs: list[str] | None = None) -> dict[str, Any]:
    """One council: that council. Several: the first; every record carries its own provenance."""
    if checked:
        first, publishers = checked[0], [item["council_name"] for item in checked]
        return provenance(first["source_url"], "; ".join(publishers), retrieved_at=first["retrieved_at"])
    slug = (slugs or ["hastings"])[0]
    return provenance(f"https://{COUNCILS[slug][1]}/", COUNCILS[slug][0])


def cmd_meetings(args: argparse.Namespace) -> dict[str, Any]:
    _, checked, meetings, scope = gather(args)
    shown = meetings[: args.limit]
    scope["total_matches"], scope["returned"] = len(meetings), len(shown)
    if len(shown) < len(meetings):
        scope["complete"] = False
        scope["warnings"].append(f"Showing {len(shown)} of {len(meetings)} entries; raise --limit or narrow the dates.")
    return result_envelope(shown, {**base_meta(checked), **scope})


def plain_words(text: str) -> list[str]:
    """Words without case, macrons or punctuation, so "long-term" finds "Long Term"."""
    return re.findall(r"[a-z0-9]+", re.sub(r"['\u2018\u2019]", "", ic.fold(text)))


def cmd_search(args: argparse.Namespace) -> dict[str, Any]:
    words = plain_words(args.query)
    if not words or any(c.isalpha() and not plain_words(c) for c in args.query):
        raise CliError(2, "give at least one word to search for, in Latin letters")
    fetcher, checked, meetings, scope = gather(args)
    results: list[dict[str, Any]] = []
    pdf_only: list[dict[str, Any]] = []
    unread: list[dict[str, Any]] = []
    no_agenda = searched = beyond_limit = 0
    for meeting in meetings:
        agendas = [d for d in meeting["documents"] if d["type"] == "agenda"]
        about = {k: meeting[k] for k in ("council", "council_name", "committee", "date", "status")}
        if not agendas:
            no_agenda += meeting["entry_type"] != "released_document"
            continue
        pages = [d["url"] for d in agendas if d["format"] == "html"]
        if not pages:
            pdf_only.append({**about, "agenda_url": agendas[0]["url"]})
            continue
        if searched + len(unread) >= args.max_agendas:
            beyond_limit += 1
            continue
        try:
            items = []
            for page_url in pages:
                index = ic.agenda_index_url(page_url)
                if not index:
                    raise ic.LayoutError("the agenda link has a new form")
                items += ic.parse_agenda_index(fetcher.get(index), index)
        except (CliError, ic.LayoutError) as exc:
            unread.append({**about, "agenda_url": pages[0], "message": str(exc)})
            continue
        searched += 1
        for item in items:
            title = " ".join(plain_words(item["title"]))
            if all(word in title for word in words):
                results.append({
                    **about, "start": meeting["start"], "utc_offset": meeting["utc_offset"],
                    "item_title": item["title"], "item_url": item["url"], "agenda_url": pages[0],
                    "source_url": meeting["source_url"], "publisher": meeting["publisher"],
                    "retrieved_at": utc_now(),
                })
    scope["search"] = {
        "query": args.query, "matching": "every word, in the item title only",
        "meetings_in_range": len(meetings), "agendas_searched": searched, "meetings_without_agenda": no_agenda,
        "pdf_only_not_searched": pdf_only, "agendas_not_read": unread, "agendas_beyond_limit": beyond_limit,
    }
    if pdf_only:
        scope["warnings"].append(f"{len(pdf_only)} agenda(s) are published only as PDF. Their text was not searched; see pdf_only_not_searched for links.")
    if no_agenda:
        scope["warnings"].append(f"{no_agenda} meeting(s) in this range have no agenda link, so what they covered was not searched.")
    if unread:
        scope["warnings"].append(f"{len(unread)} agenda(s) could not be read; see agendas_not_read.")
    if beyond_limit:
        scope["warnings"].append(f"{beyond_limit} more agenda(s) were not opened; raise --max-agendas (up to 60) or narrow the search.")
    scope["warnings"].append("Only item titles were searched, not report text, attachments or minutes.")
    scope["complete"] = scope["complete"] and not (pdf_only or unread or beyond_limit or no_agenda)
    if not searched and unread and not pdf_only:
        raise CliError(5, f"no agenda could be read: {unread[0]['message']}")
    return result_envelope(results, {**base_meta(checked), **scope})


def cmd_coverage(args: argparse.Namespace) -> dict[str, Any]:
    slugs = council_slugs(args.council)
    checked, failed = read_councils(Fetcher(args.timeout), slugs, None, None)
    raise_if_all_failed(checked, failed)
    today = now_nz().date()
    results = []
    for item in checked:
        meetings = item["meetings"]
        agendas = [[d["format"] for d in m["documents"] if d["type"] == "agenda"] for m in meetings]
        html_count = sum("html" in formats for formats in agendas)
        any_count = sum(bool(formats) for formats in agendas)
        newest = max((m["date"] for m in meetings), default=None)
        quiet = quiet_days(newest, today) if newest else None
        results.append({
            "council": item["council"], "council_name": item["council_name"], "platform": PLATFORM, "layout": item["layout"],
            "status": "no_meetings_listed" if not newest else "stale" if quiet > 45 else "working",
            "newest_meeting": newest, "years_read": item["years_read"], "history_from": item["history_from"],
            "entries_read": len(meetings), "with_agenda": any_count, "agenda_titles_searchable": html_count,
            "agenda_pdf_only": any_count - html_count,
            "with_minutes": sum(any(d["type"] == "minutes" for d in m["documents"]) for m in meetings),
            "livestream_page": item["livestream_page"],
            "source_url": item["source_url"], "publisher": item["council_name"], "retrieved_at": item["retrieved_at"],
        })
    for item in failed:
        results.append({
            "council": item["council"], "council_name": item["council_name"], "platform": PLATFORM, "status": "failed",
            "newest_meeting": None, "message": item["message"], "source_url": item["source_url"],
            "publisher": item["council_name"], "retrieved_at": None,
        })
    order = {slug: index for index, slug in enumerate(slugs)}
    results.sort(key=lambda item: order[item["council"]])
    warnings = ["Councils not listed here are not covered. " + "; ".join(NOT_COVERED.values()) + "."]
    if any(item["status"] == "stale" for item in results):
        warnings.append("stale: no new meeting for over 45 days outside the summer break. The council may publish papers elsewhere.")
    return result_envelope(results, {
        **base_meta(checked), "checked": [i["council"] for i in checked], "failed": failed,
        "complete": not failed, "warnings": warnings,
    })


# --- output ----------------------------------------------------------------------

def show_start(record: dict[str, Any]) -> str:
    if record.get("start"):
        extra = f" ({record['time_note']})" if record.get("time_note") else ""
        return record["start"][:16].replace("T", " ") + " " + record["utc_offset"] + extra
    note = f"; {record['time_text']}" if record.get("time_text") else ""
    note += f"; {record['time_note']}" if record.get("time_note") else ""
    return f"{record['date']} (NZ date, {record['utc_offset']}; no clock time given{note})"


def print_human(command: str, payload: dict[str, Any]) -> None:
    meta, results = payload["meta"], payload["results"]
    for record in results:
        if command == "coverage":
            if record["status"] == "failed":
                print(f"{record['council_name']}: FAILED - {record['message']}")
                continue
            print(
                f"{record['council_name']}: {record['status']} | {record['platform']} ({record['layout']}) | newest meeting {record['newest_meeting']} | "
                f"{record['entries_read']} entries in {', '.join(map(str, record['years_read']))}: {record['with_agenda']} with agenda "
                f"({record['agenda_pdf_only']} PDF only), {record['with_minutes']} with minutes | history from {record['history_from']}"
            )
        elif command == "search":
            print(f"{show_start(record)} | {record['council_name']} | {record['committee']} | {record['status']}")
            print(f"  {record['item_title']}\n  {record['item_url']}")
        else:
            label = record["status"] + (f" ({record['status_text']})" if record["status_text"] else "")
            print(f"{show_start(record)} | {record['council_name']} | {record['committee']} | {label}")
            if record["released_document"]:
                print(f"  released report, not a meeting: {record['released_document']}")
            for document in record["documents"]:
                print(f"  {document['type'].replace('_', ' ')} [{document['format']}]: {document['url']}")
            if record["livestream_page"]:
                print(f"  council livestream page: {record['livestream_page']}")
    if command != "coverage":
        names = ", ".join(item["council_name"] for item in meta["checked"])
        if not results:
            what = "matching agenda items" if command == "search" else "meetings"
            print(f"No {what} found from {meta['from']} to {meta['to'] or 'the newest listed'}.")
        elif command == "meetings":
            print(f"{meta['returned']} of {meta['total_matches']} entries, {meta['order']}.")
        if command == "search":
            print(f"Searched {meta['search']['agendas_searched']} agenda(s) across {meta['search']['meetings_in_range']} entries.")
        print(f"Checked: {names}")
    print(f"Complete: {'yes' if meta['complete'] else 'no'}")
    for warning in meta["warnings"]:
        print(f"Note: {warning}")
    print(f"Source: {meta['source_url']} | retrieved {meta['retrieved_at']}")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="New Zealand council meetings, agendas and minutes from InfoCouncil sites")
    commands = parser.add_subparsers(dest="command", required=True)

    def common(command: argparse.ArgumentParser) -> None:
        command.add_argument("--council", action="append", metavar="NAME", help="council name or short name; repeat for several (default: all)")
        command.add_argument("--timeout", type=bounded(1, 60, float), default=20, help="seconds to wait for each request (default: 20)")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")

    def filters(command: argparse.ArgumentParser) -> None:
        command.add_argument("--committee", metavar="TEXT", help="only meetings whose name contains TEXT")
        command.add_argument("--from", dest="start", type=iso_date, metavar="YYYY-MM-DD", help="first NZ date (default: 30 days ago)")
        command.add_argument("--to", dest="end", type=iso_date, metavar="YYYY-MM-DD", help="last NZ date (default: newest listed)")

    meetings = commands.add_parser("meetings", help="list meetings with status and links to papers")
    filters(meetings)
    meetings.add_argument("--limit", type=bounded(1, 1000, int), default=100, help="most entries to return (default: 100)")
    common(meetings)

    search = commands.add_parser("search", help="search agenda item titles")
    search.add_argument("query", help="words that must all appear in an item title")
    filters(search)
    search.add_argument("--max-agendas", type=bounded(1, 60, int), default=20, help="most agendas to open (default: 20)")
    common(search)

    common(commands.add_parser("coverage", help="show each council's platform, what works and its newest meeting"))
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    as_json, slugs = "--json" in argv, None
    try:
        args = build_parser().parse_args(argv)
        slugs = council_slugs(args.council)
        payload = {"meetings": cmd_meetings, "search": cmd_search, "coverage": cmd_coverage}[args.command](args)
    except CliError as exc:
        if as_json:
            print(json.dumps(error_envelope(exc.code, str(exc), base_meta([], slugs), retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-council-meetings: {exc}", file=sys.stderr)
        return exc.code
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print_human(args.command, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
