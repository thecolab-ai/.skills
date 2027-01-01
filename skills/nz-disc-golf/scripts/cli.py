#!/usr/bin/env python3
"""Find sanctioned New Zealand disc golf events."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "New Zealand Disc Golf"
CALENDAR = "https://nzdg-crm.vercel.app/events"
API = "https://nzdg-crm.vercel.app/api/events/public"
NOTE = ("NZDG-approved listings only. Dates can differ from other calendars. League ranges do not "
        "confirm individual rounds. Last update, cancellations and entry availability unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return plain(text)


def label(value, optional=False):
    if not isinstance(value, str) or "\ufffd" in value or "<" in value or (not optional and not value.strip()):
        raise ValueError("Missing or unexpected event field")
    return " ".join(value.split()) or None


def day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError("Invalid calendar date")
    return value


def event(item, repeated):
    if not isinstance(item, dict) or type(item.get("nzdgApproved")) is not bool:
        raise ValueError("Missing approval indicator")
    key = label(item["id"])
    flags = ("tour", "major", "isPdga", "community", "sanctionRulesExempt")
    if any(type(item[k]) is not bool for k in flags) or key in repeated:
        raise ValueError("Repeated, inconsistent or invalid approval record")
    start, end = day(item["start_date"]), day(item["end_date"])
    if start > end:
        raise ValueError("Reversed event dates")
    if not item["nzdgApproved"]:
        label(item["tournament_name"])
        if item["status"] not in ("pending", "declined") and not (item["community"] and item["status"] == "approved"):
            raise ValueError("Unrecognised approval status")
        return None
    if item["status"] != "approved" or item["community"]:
        raise ValueError("Inconsistent approval record")
    link = label(item["pdgaEventUrl"], True)
    if link and not re.fullmatch(r"https://www\.pdga\.com/tour/event/\d+", link):
        raise ValueError("Unexpected event link")
    return dict(name=label(item["tournament_name"]), start_date=start, end_date=end,
                city=label(item["city"]), region=label(item["region"], True),
                venue=label(item["venueName"], True), tier=label(item["tier"]),
                format=label(item["format"], True), tour=item["tour"], major=item["major"],
                points_badge=label(item["pointsBadge"], True), pdga=item["isPdga"], pdga_url=link,
                sanction_rules_exempt=item["sanctionRulesExempt"],
                exemption_note=label(item["sanctionExemptionNote"], True))


def listings(data, skipped, unknown_divisions):
    if not isinstance(data, dict) or set(data) != {"events"} or not isinstance(data["events"], list):
        raise ValueError("Changed or paginated NZDG response")
    # When reporting no approved events, validate the excluded records too.
    # Otherwise pending drafts need not have their final calendar details yet.
    has_approved = any(isinstance(e, dict) and e.get("nzdgApproved") is True for e in data["events"])
    # Excluded drafts must not invalidate an approved event sharing their ID.
    records = [(position, item) for position, item in enumerate(data["events"], 1)
               if not (has_approved and isinstance(item, dict) and item.get("nzdgApproved") is False
                       and item.get("status") in ("pending", "declined"))]
    seen, repeated, rows = set(), set(), []
    for _, item in records:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            key = " ".join(item["id"].split())
            if key in seen:
                repeated.add(key)
            seen.add(key)
    for position, item in records:
        try:
            row = event(item, repeated)
        except (ValueError, KeyError):
            name = item.get("tournament_name") if isinstance(item, dict) else None
            name = name.strip() if isinstance(name, str) and "<" not in name else ""
            skipped.append(f"{name or 'event'} (row {position})")
            continue
        if row:
            divisions = item.get("divisions")
            try:
                row["divisions"] = label(divisions, True) if divisions is not None else None
            except ValueError:
                row["divisions"] = None
                unknown_divisions.append((row, position))
            rows.append(row)
    return sorted(rows, key=lambda r: (r["start_date"], r["name"]))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--on", metavar="YYYY-MM-DD", help="Date within the published range, including past events")
    parser.add_argument("--search", help="Part of a name, venue, region, city, format or divisions, or Major")
    parser.add_argument("--tour", action="store_true", help="Only events with the Tour flag")
    parser.add_argument("--json", action="store_true")
    url = API
    try:
        args = parser.parse_args(argv)
        term = fold((args.search or "").strip())
        if args.search is not None and not term:
            raise Invalid("Enter nonblank search text")
        if args.on is not None:
            try:
                day(args.on)
            except ValueError:
                raise Invalid("Use YYYY-MM-DD") from None
        raw, _, final = nzfetch.fetch_bytes(API, allowed_hosts=["nzdg-crm.vercel.app"], timeout=14,
                                            max_bytes=1500000, accept="application/json,*/*", expect_json=True)
        if final.removesuffix("/") != API:
            raise ValueError("Unexpected calendar redirect")
        data = json.loads(raw.decode("utf-8"))
        skipped, unknown_divisions = [], []
        listed = listings(data, skipped, unknown_divisions)
        today = datetime.now(NZ).date().isoformat()
        target = args.on or today
        in_range = any(r["end_date"] >= target for r in listed)

        def eligible(row):
            return (row["end_date"] >= target and (not args.on or row["start_date"] <= target)
                    and (not args.tour or row["tour"]))

        fields = ("name", "city", "region", "venue", "format", "divisions")
        rows = [r for r in listed if eligible(r) and (
            (term == "major" and r["major"]) or any(term in fold(r[k]) for k in fields))]
        warning = NOTE
        affected = [f"{r['name']} (row {pos})" for r, pos in unknown_divisions if eligible(r)]
        if affected:
            warning += f" Unreadable divisions for {', '.join(affected)}."
        if skipped:
            warning += f" Skipped {len(skipped)} unreadable listings: {', '.join(skipped)}."
        if not rows and (skipped or (term and affected)):
            raise ValueError(warning)
        if not rows:
            warning = "No approved events listed for this period. Coverage unknown. " + warning
        if not rows and (in_range or (args.on and listed)):
            raise Invalid("No matching approved listing. Coverage unknown.")
        meta = provenance(API, OWNER)
        meta.update(calendar=CALENDAR, listed=len(listed), returned=len(rows), source_rows=len(data["events"]),
                    paging_complete=True, partial=True, warning=warning, latest_data=None,
                    time_zone="Pacific/Auckland",
                    on=args.on, ending_on_or_after=target, today=today)
        result = result_envelope(rows, meta)
    except (ValueError, KeyError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify NZDG calendar: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']} | {len(rows)}/{len(listed)} | Pacific/Auckland")
        print(meta["warning"])
        for r in rows:
            print(r["start_date"], r["end_date"], r["name"], r["city"], r["region"] or "region unknown",
                  r["venue"] or "venue unknown", sep=" | ")
            print("Tier", r["tier"], r["format"] or "format unknown", r["divisions"] or "divisions unknown",
                  "Tour", r["tour"], "Major", r["major"],
                  r["points_badge"] or "", "PDGA", r["pdga"], r["pdga_url"] or "link unknown")
            if r["sanction_rules_exempt"]:
                print(r["exemption_note"] or "Sanctioning exemption, details unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
