#!/usr/bin/env python3
"""World Netball team rankings through the published match cutoff."""
import argparse
import html
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

URL = "https://netball.sport/events-and-results/world-rankings-hub/current-world-rankings/"
CREDIT = "© World Netball. Personal extracts with attribution. Commercial use requires a licence."
COLUMNS = ["Ranking", "Flag", "Team", "Played", "Weighted", "Points", "Rating"]
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(text.split())


class Rankings(HTMLParser):
    """Keep row boundaries even when the source hides or withdraws a cell."""
    def __init__(self):
        super().__init__()
        self.hidden = []
        self.before = []
        self.after = []
        self.rows = []
        self.row = self.cell = None
        self.table = self.ended = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        style = re.sub(r"\s", "", attr.get("style") or "").lower()
        if self.hidden or tag in ("script", "style", "template", "del", "s", "strike", "noscript") or (
                "hidden" in attr or attr.get("aria-hidden") == "true" or "display:none" in style
                or "visibility:hidden" in style or "line-through" in style):
            if self.table and tag == "tr":
                self.rows.append(None)
            if self.row is not None and tag != "img":
                self.bad = True
            if tag not in VOID:
                self.hidden.append(tag)
            return
        if tag == "table":
            if self.table or self.ended:
                raise ValueError("Unexpected additional table")
            self.table = True
        elif self.table and tag == "tr":
            if self.row is not None:
                raise ValueError("Unclosed ranking row")
            self.row, self.bad = [], False
        elif self.row is not None and tag in ("td", "th"):
            if self.cell is not None or any(attr.get(k, "1") != "1" for k in ("rowspan", "colspan")):
                self.bad = True
            self.cell = []
        elif tag == "br":
            self.handle_data(" ")

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
            return
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(clean("".join(self.cell)))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(None if self.bad or self.cell is not None else self.row)
            self.row = self.cell = None
        elif tag == "table" and self.table:
            if self.row is not None:
                raise ValueError("Incomplete ranking row")
            self.table, self.ended = False, True

    def handle_data(self, text):
        if self.hidden:
            return
        if self.cell is not None:
            self.cell.append(text)
        elif not self.table:
            (self.after if self.ended else self.before).append(text)


def number(value):
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", value):
        raise ValueError("Invalid count")
    return int(value.replace(",", ""))


def parse(page, now):
    empty_page.no_next_page(page)
    parser = Rankings()
    parser.feed(page)
    parser.close()
    if (not parser.ended or len(parser.rows) < 2 or parser.rows[0] != COLUMNS
            or not clean(" ".join(parser.after)).startswith("Points:")
            or re.search(r'tablepress[-_]pagination|data-paging=["\x27]true|class="[^"]*paginate_button', page, re.I)):
        raise ValueError("Missing, changed or paginated rankings")
    dates = re.findall(r"Based on matches up to (\d+:\d+[ap]m GMT \d+)(?:st|nd|rd|th) ([A-Za-z]+ \d{4})",
                       clean(" ".join(parser.before)), re.I)
    if len(dates) != 1:
        raise ValueError("Missing or ambiguous match cutoff")
    cutoff = datetime.strptime(" ".join(dates[0]), "%I:%M%p GMT %d %B %Y").replace(tzinfo=timezone.utc)
    if cutoff > now:
        raise ValueError(f"Match cutoff {cutoff} is in the future")

    raw = parser.rows[1:]
    names = Counter(r[2].casefold() for r in raw if r and len(r) == 7)
    rows, skipped = [], []
    for pos, cells in enumerate(raw, 1):
        try:
            rank, flag, team, played, weighted, points, rating = cells or []
            if not team or "\ufffd" in team or names[team.casefold()] != 1:
                raise ValueError("Missing or duplicate team")
            rank, played, weighted, points, rating = map(number, [rank, played, weighted, points, rating])
            if not rank or not 0 < weighted <= played:
                raise ValueError("Invalid rank or match count")
            rows.append(dict(team=team, rank=rank, matches_played=played,
                             weighted_matches=weighted, points=points, rating=rating))
        except ValueError:
            skipped.append(dict(row=pos, team=cells[2] if cells and len(cells) == 7 else None))
    if not rows:
        raise ValueError("No readable rankings")
    return cutoff, rows, skipped


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--team", help="exact table name (default Australia and New Zealand)")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "World Netball", licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        wanted = ["Australia", "New Zealand"] if args.team is None else [clean(args.team)]
        if not all(map(plain, wanted)):
            raise Invalid("Supply a team name")
        page = nzfetch.fetch_text(URL, allowed_hosts={"netball.sport"}, timeout=15, max_bytes=1500000, same_page=True)
        now = now or datetime.now(timezone.utc)
        cutoff, rows, skipped = parse(page, now)
        selected = {plain(name) for name in wanted}
        found = [r for r in rows if plain(r["team"]) in selected]
        missing = sorted(selected - {plain(r["team"]) for r in found})
        meta.update(latest_data=cutoff.isoformat(), retrieved_at=now.isoformat(),
                    total=len(rows) + len(skipped), returned=len(found), paging_complete=True,
                    partial=bool(skipped or missing), skipped=skipped, skipped_count=len(skipped),
                    missing_teams=missing)
        if now - cutoff > timedelta(days=120):
            meta["warning"] = "Match cutoff is over 120 days old."
        if not found:
            if skipped:
                raise ValueError("No verified match in partial table")
            raise Invalid("No matching ranked team. Use the name printed in the World Netball table.")
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source unavailable: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify rankings: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, URL, sep="\n")
        print(f"Matches through {m['latest_data']} | retrieved {m['retrieved_at']}")
        print(f"{m['returned']} of {m['total']} ranked rows, one table")
        if "warning" in m:
            print(m["warning"])
        if m["partial"]:
            print("Partial. Missing teams", m["missing_teams"], "skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print("#{rank} {team} | {matches_played} matches, {weighted_matches} weighted | "
                  "{points} points | rating {rating}".format(**r))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
