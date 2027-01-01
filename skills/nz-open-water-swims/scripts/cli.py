#!/usr/bin/env python3
"""Read the default Ocean Swims NZ season, including earlier dates and backup listings."""
import html
import unicodedata
import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime
import nzfetch

HOST = "oceanswims.nz"
ROOT = "https://" + HOST
API = ROOT + "/api/events"
OWNER = "Ocean Swims NZ"
ZONE = "Pacific/Auckland"
NOTE = ("Community calendar, Pacific/Auckland dates only. Includes past dates and possible backups. "
        "Check with organisers for changes, starts or cancellations. No safety or entry information. "
        "Cache time is not the event update date, which is unknown.")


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


def join_backup(text):
    # The season mixes “Back up date” and “Backup date”.
    return re.sub(r"\bback up\b", "backup", text)


def verify_url(url, final):
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc != HOST
            or actual.path.removesuffix("/") != requested.path
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True))):
        raise ValueError("Unexpected redirect or changed search parameters")


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def read_season(now):
    records, offset, snapshot = [], 0, None
    stale = False
    url = API
    for page in range(1, 11):
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1500000,
                                            accept="application/json,*/*", expect_json=True)
        verify_url(url, final)
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
        if not isinstance(data, dict):
            raise ValueError
        year, total, limit = data["season"], data["total"], data["limit"]
        stamp = datetime.fromisoformat(data["cache_fetched_at"].replace("Z", "+00:00"))
        if type(data["cache_is_stale"]) is not bool or stamp - now > timedelta(minutes=5):
            raise ValueError("Invalid calendar cache")
        stale = stale or data["cache_is_stale"] or now - stamp > timedelta(days=1)
        batch = data["events"]
        if (type(data["api_version"]) is not int or data["api_version"] != 1 or not isinstance(batch, list)
                or any(type(v) is not int for v in (year, total, limit, data["offset"]))
                or year not in (now.year - 1, now.year) or data["offset"] != offset
                or limit <= 0 or total < 0 or len(batch) != min(total - offset, limit)):
            raise ValueError
        if not total and set(data) != {"api_version", "season", "cache_fetched_at", "cache_is_stale",
                                         "total", "offset", "limit", "next_offset", "events"}:
            raise ValueError("Unexpected empty calendar response")
        if snapshot is None:
            snapshot = (year, total, limit, stamp)
        if snapshot != (year, total, limit, stamp):
            raise ValueError
        records.extend(batch)
        offset += len(batch)
        if offset == total:
            if data["next_offset"] is not None:
                raise ValueError
            return year, stamp, records, page, stale
        if type(data["next_offset"]) is not int or data["next_offset"] != offset:
            raise ValueError
        url = API + "?" + urlencode(dict(season=year, offset=offset))
    raise ValueError("Too many pages")


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError
    return value.strip()


def listing(raw, year, today):
    if raw["country"] != "NZ" or raw["timezone"] != ZONE or raw["season"] != year:
        raise ValueError
    day = date.fromisoformat(raw["date"])
    name = text(raw["name"])
    if day.year not in (year, year + 1):
        raise ValueError
    warnings = []
    slug = raw["slug"]
    if not re.fullmatch(r"[a-z0-9-]*", slug) or raw["url"] != f"{ROOT}/{year}/{slug}":
        raise ValueError
    if not slug:
        warnings.append("Season link only")
    location = text(raw["location"]) if raw.get("location") else None
    if not location:
        warnings.append("Location unknown")
    distances = text(raw["distances_text"]) if raw.get("distances_text") else None
    metres = raw.get("distances_metres")
    if not distances:
        warnings.append("Distances unknown")
    elif (not isinstance(metres, list) or not metres or not all(type(d) is int and d > 0 for d in metres)
          or re.search(r"\d\.\s*k?m", distances, re.I)):
        warnings.append("Distance text unverified. Do not infer missing digits.")
    link = raw.get("source_url")
    if link:
        parts = urlsplit(link)
        if parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None:
            link = None
    if not link:
        warnings.append("Organiser link unknown")
    calendar_url = raw.get("calendar_url")
    if not slug or calendar_url != raw["url"] + "/calendar.ics":
        calendar_url = None
    state = text(raw["event_status"]) if raw.get("event_status") else None
    if not state:
        warnings.append("Calendar status unknown")
    return dict(name=name, date=day.isoformat(), date_passed=day < today, location=location,
                backup_label=bool(re.search(r"\bbackup\b", join_backup(plain(name)))), distances_text=distances,
                event_status=state, status_text=text(raw["status_text"]) if raw.get("status_text") else None,
                url=raw["url"], organiser_url=link, calendar_url=calendar_url, warnings=warnings)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", metavar="YYYY-MM")
    parser.add_argument("--search", help="substring of the swim name or place")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search or "")
        joined = join_backup(term)
        if args.search is not None and not term:
            raise Invalid("Supply a nonblank search")
        if args.month is not None and not re.fullmatch(r"[1-9][0-9]{3}-(?:0[1-9]|1[0-2])", args.month):
            raise Invalid("Use YYYY-MM")
        now = datetime.now(nztime.NZ)
        year, stamp, records, pages, stale = read_season(now)
        rows, skipped, seen = [], [], set()
        for i, raw in enumerate(records, 1):
            try:
                row = listing(raw, year, now.date())
                identity = (row["date"], row["name"], row["location"])
                if identity in seen:
                    raise ValueError
                seen.add(identity)
            except (TypeError, KeyError, ValueError, AttributeError):
                name = raw.get("name") if isinstance(raw, dict) else None
                skipped.append(f"record {i}" + (f" {name}" if isinstance(name, str) else ""))
                continue
            if args.month and row["date"][:7] != args.month:
                continue
            # Keep partial substrings of the original spelling searchable too.
            fields = (plain(row["name"]), plain(row["location"]))
            if any(term in field or joined in join_backup(field) for field in fields):
                rows.append(row)
        meta = provenance(API, OWNER, licence="No reuse licence identified")
        meta.update(season=f"{year}/{year + 1}", calendar_url=f"{ROOT}/{year}/", timezone=ZONE,
                    cache_fetched_at=stamp.isoformat(), today=now.date().isoformat(), note=NOTE + (
                        " Stale calendar. Event changes may be missing." if stale else ""),
                    pages=pages, paging_complete=True, total=len(records), returned=len(rows),
                    partial=bool(skipped or any(r["warnings"] for r in rows)), skipped=skipped,
                    skipped_count=len(skipped))
        if not records:
            meta["note"] += " None listed. Other swims may exist."
        elif not rows:
            if skipped:
                return error_envelope(6, "No verified match and some records unreadable", meta)
            return error_envelope(2, "No matches in season " + meta["season"], meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(API, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, "Calendar unavailable: " + str(exc), provenance(API, OWNER),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return error_envelope(6, "Cannot verify calendar freshness, season or pagination", provenance(API, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m.get("skipped", ""), m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(m["season"], m["source_url"], "retrieved", m["retrieved_at"], "cache", m["cache_fetched_at"])
        print(m["returned"], "of", m["total"], "listings across", m["pages"], "pages.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in doc["results"]:
            print(r["date"], r["name"], "|", r["location"] or "unknown", "|", r["distances_text"] or "unknown",
                  "|", r["event_status"] or "unknown", r["status_text"] or "")
            print(r["url"], r["organiser_url"] or "", r["calendar_url"] or "", "past" if r["date_passed"] else "",
                  "backup" if r["backup_label"] else "", *r["warnings"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
