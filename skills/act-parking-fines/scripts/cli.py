#!/usr/bin/env python3
"""Read historical monthly parking infringement counts and reported penalty amounts in the ACT."""
import html
import unicodedata
import argparse
import json
import re
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.data.act.gov.au"
ID = "dnuu-bn2s"
SOURCE = f"https://{HOST}/Transport/Parking-Offences-and-Fines/{ID}"
OWNER = "Access Canberra, ACT Government"
TYPES = ("PIN", "PIN_LPR", "PIN_MAO")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_json(url, max_bytes):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=max_bytes,
                                        expect_json=True, accept="application/json,*/*")
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or query")
    return json.loads(body.decode("utf-8"))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def resource(**params):
    time.sleep(1)  # Portal crawl delay
    query = urlencode({"$" + k: v for k, v in params.items()})
    rows = fetch_json(f"https://{HOST}/resource/{ID}.json?{query}", 2_000_000)
    if not isinstance(rows, list):
        raise ValueError("empty or changed data response")
    return rows


NOTE = ("Historical daily aggregates by offence date. Coverage may change. Amounts are recorded penalties "
        "in AUD. Collections and current fine rates unknown. A missing amount makes that total unknown.")


def totals(rows):
    missing = sum(1 for r in rows if r.get("sum_of_penalty_amount") is None)
    return dict(infringements=sum(int(r["infringement_count"]) for r in rows),
                penalty_aud=None if missing else sum(int(r["sum_of_penalty_amount"]) for r in rows),
                rows_missing_amount=missing)


def verified_rows(rows, stats, month):
    if not isinstance(stats, dict):
        raise ValueError("Unexpected parking summary")
    if not rows:
        # A sum over no groups can be omitted, null or an explicit zero.
        if (set(stats) not in ({"n", "amounts"}, {"n", "amounts", "tickets"})
                or any(str(stats[k]) != "0" for k in ("n", "amounts"))
                or (stats.get("tickets") is not None and str(stats["tickets"]) != "0")):
            raise ValueError("Invalid counts for empty response")
    elif set(stats) != {"n", "amounts", "tickets"}:
        raise ValueError("Unexpected parking summary")
    if rows and any(not re.fullmatch(r"[0-9]+", str(value)) for value in stats.values()):
        raise ValueError("Expected whole-number counts")
    if len(rows) != int(stats["n"]) or len(rows) >= 5000:
        raise ValueError("truncated month")
    seen, good, skipped = set(), [], []
    tickets = unknown_counts = amounts = unreadable = 0
    for pos, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not row:
            unreadable += 1
            unknown_counts += 1
            skipped.append(dict(row=pos, reason="Unreadable daily group"))
            continue
        if any(k in row for k in ("error", "next", "nextPage", "nextRecord")):
            raise ValueError("Incomplete data response")
        kind, place, offence = row.get("inf_type"), row.get("offence_location"), row.get("offence_desc")
        count = row.get("infringement_count")
        amount = row.get("sum_of_penalty_amount")
        amounts += amount is not None
        valid_count = isinstance(count, str) and re.fullmatch("[1-9][0-9]*", count)
        if valid_count:
            tickets += int(count)
        else:
            unknown_counts += 1
        try:
            day = datetime.strptime(row.get("date"), "%Y-%m-%dT00:00:00.000").date()
        except (ValueError, TypeError):
            day = None
        if day and day.isoformat()[:7] != month:
            raise ValueError("Offence outside requested month")
        if not day:
            reason = "Invalid date"
        elif kind not in TYPES or not isinstance(place, str) or not isinstance(offence, str) or not plain(offence):
            reason = "Invalid notice type, location or offence"
        else:
            key = (day, kind, place, offence)
            if key in seen:
                raise ValueError("Duplicate daily group")
            seen.add(key)
            if not valid_count:
                reason = "Invalid infringement count"
            elif amount is not None and (not isinstance(amount, str) or not re.fullmatch("[0-9]+", amount)):
                reason = "Invalid penalty amount"
            else:
                good.append(row)
                continue
        skipped.append(dict(row=pos, date=day.isoformat() if day else None,
                            location=place if isinstance(place, str) else None,
                            offence=offence if isinstance(offence, str) else None, reason=reason))
    # Include readable counts from skipped rows in the independent month checks.
    if not amounts <= int(stats["amounts"]) <= amounts + unreadable:
        raise ValueError("changed amount coverage")
    if rows:
        remaining = int(stats["tickets"]) - tickets
        if remaining < unknown_counts or (not unknown_counts and remaining):
            raise ValueError("inconsistent infringement total")
    return good, skipped


def summarise(rows, args):
    groups, matched = defaultdict(list), []
    unlocated = 0
    notice_type = getattr(args, "notice_type", None)
    for row in rows:
        place, offence = row["offence_location"], row["offence_desc"]
        if not place.strip():
            unlocated += int(row["infringement_count"])
        if notice_type and row["inf_type"] != notice_type:
            continue
        if args.location and plain(place) != plain(args.location):
            continue
        if args.offence and plain(args.offence) not in plain(offence):
            continue
        groups[offence].append(row)
        matched.append(row)
    results = [dict(offence=key, **totals(batch)) for key, batch in groups.items()]
    return sorted(results, key=lambda x: (-x["infringements"], x["offence"])), totals(matched), unlocated


def lookup(args):
    if not re.fullmatch("20[0-9]{2}-(0[1-9]|1[0-2])", args.month):
        raise Invalid("expected YYYY-MM")
    if any(v is not None and not plain(v) for v in (args.location, args.offence)):
        raise Invalid("supply nonblank filters")
    view = fetch_json(f"https://{HOST}/api/views/{ID}.json", 500000)
    if not isinstance(view, dict) or any(k in view for k in ("error", "next", "nextPage", "nextRecord")):
        raise ValueError("Incomplete dataset metadata")
    if (view["id"] != ID or view["licenseId"] != "CC_40_BY" or view["attribution"] != "Access Canberra"
            or type(view["rowsUpdatedAt"]) is not int):
        raise ValueError("changed register or licence")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    dates = {c["fieldName"]: c for c in view["columns"]}["date"]["cachedContents"]
    first, last = (datetime.strptime(dates[k], "%Y-%m-%dT00:00:00.000").date() for k in ("smallest", "largest"))
    now = datetime.now(timezone.utc)
    if first > last or updated > now or (now.date() - last).days < -1:
        raise ValueError("invalid offence register dates")
    stale = max((now - updated).days, (now.date() - last).days) > 62
    start = date.fromisoformat(args.month + "-01")
    end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    if start < first or end > last:
        raise Invalid(f"choose a month from {first} before the latest month beginning {last.replace(day=1)}")
    where = f"date >= '{start}' and date < '{end}'"
    stats, = resource(select="count(*) as n,count(sum_of_penalty_amount) as amounts,sum(infringement_count) as tickets",
                      where=where)
    rows = resource(where=where, order=":id", limit=5000)
    good, skipped = verified_rows(rows, stats, args.month)
    results, counts, unlocated = summarise(good, args)
    meta = provenance(SOURCE, OWNER, licence="CC BY 4.0", latest_data=last.isoformat())
    meta.update(source_updated=updated.isoformat(), month=args.month, location=args.location, offence=args.offence,
                notice_type=getattr(args, "notice_type", None), month_source_rows=len(rows), paging_complete=True,
                partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
    if rows and not results:
        if skipped:
            return error_envelope(6, "Cannot verify matches with skipped daily groups", meta)
        raise Invalid("no published groups for that month and filters")
    meta.update(month_unlocated_infringements=None if skipped else unlocated, groups=len(results),
                warning=("Register over 62 days old. " if stale else "") + NOTE, **counts)
    if skipped:
        meta["warning"] += f" Partial totals for verified rows only. Skipped {len(skipped)} daily groups."
    if not rows:
        meta["warning"] += " None listed this month. Actual infringements unknown."
    return result_envelope(results, meta)


def display(result):
    meta = result["meta"]
    print(meta["warning"])
    for item in meta["skipped"]:
        print("Skipped", item)
    print(meta["month"], meta["location"] or "ACT", meta["notice_type"] or "all notice types",
          "|", meta["groups"], "offences, all pages", "| ACT notices without location",
          "unknown" if meta["partial"] else meta["month_unlocated_infringements"])
    for row in [meta] + result["results"]:
        amount = row["penalty_aud"]
        print(row.get("offence", "") if row is not meta else "Matches", "|", row["infringements"],
              "infringements | AUD", "unknown" if amount is None else amount, "| missing amounts", row["rows_missing_amount"])
    print(OWNER, "| CC BY 4.0 | latest offence", meta["latest_data"], "| retrieved", meta["retrieved_at"], SOURCE)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("month", help="YYYY-MM")
    parser.add_argument("--location", help="exact location label")
    parser.add_argument("--offence", help="part of offence description")
    parser.add_argument("--type", dest="notice_type", type=str.upper, choices=TYPES, help="infringement type")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        data = lookup(parser.parse_args(argv))
        if "--json" in argv:
            print(json.dumps(data, ensure_ascii=False))
        elif "error" in data:
            print(data["error"]["message"], data["meta"]["skipped"], file=sys.stderr)
        else:
            display(data)
        return data.get("error", {}).get("code", 0)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message, retry = 4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, OverflowError, OSError) as exc:
        code, message = 6, f"cannot verify parking register: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
