#!/usr/bin/env python3
"""Read one overall or saleyard NLRS livestock indicator from MLA."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta
import html
import json
import math
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "api-mlastatistics.mla.com.au"
BASE = "https://" + HOST
OWNER = "Meat & Livestock Australia Limited"
CREDIT = "Reproduced courtesy of Meat & Livestock Australia Limited – www.mla.com.au"
TERMS = "https://www.mla.com.au/general/Terms-and-conditions/data-and-information/"
NOTE = ("Calendar day of indicator, AEST. Values and head counts can repeat across days. "
        "Head count is for the indicator and does not establish sales that day. Currency AUD.")
FIELDS = ("indicator_id", "indicator_desc", "species_id", "indicator_units")
ALIASES = {"eyci": "Eastern Young Cattle Indicator", "wyci": "Western Young Cattle Indicator",
           "nyci": "National Young Cattle Indicator"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def same_request(url, final):
    requested, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == "https" and actual.netloc.lower() in {requested.netloc, requested.netloc + ":443"}
            and actual.path.rstrip("/") == requested.path.rstrip("/")
            and sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            == sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict")))


def fetch_json(url, **opts):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **opts)
    if not same_request(url, final):
        raise ValueError("Redirect changed the requested endpoint or search")
    return json.loads(body.decode("utf-8"))


def fetch(url, reference=False):
    data = fetch_json(url, allowed_hosts={HOST}, max_bytes=150_000, timeout=16)
    if not isinstance(data, dict) or data.get("message") != "Data returned":
        raise ValueError("MLA did not return data for this selection")
    rows = data["data"]
    if not isinstance(rows, list) or (not rows and "/report/" not in url):
        raise ValueError("No verifiable data in requested period")
    if set(data) - {"message", "total number rows", "data", "Disclaimer"}:
        raise ValueError("Unexpected MLA response fields")
    count = data.get("total number rows", len(rows) if reference else None)
    if type(count) is not int or count != len(rows):
        raise ValueError("Incomplete or paged data")
    return rows, data["Disclaimer"]


def choose(term, yard=False, skipped=None):
    key, label = ("saleyard_id", "saleyard_desc") if yard else FIELDS[:2]
    rows, _ = fetch(BASE + ("/saleyard" if yard else "/indicator"), reference=not yard)
    ids = Counter(row[key] for row in rows if isinstance(row, dict) and type(row.get(key)) in (int, str))
    valid = []
    rejected = []
    for index, row in enumerate(rows, 1):
        if (isinstance(row, dict) and isinstance(row.get(label), str) and plain(row[label])
                and (isinstance(row.get(key), str) if yard else type(row.get(key)) is int)
                and ids[row[key]] == 1):
            valid.append(row)
        else:
            rejected.append(row if isinstance(row, dict) else {})
            if skipped is None:
                raise ValueError("Invalid directory entry")
            name = (row.get(label) or row.get(key)) if isinstance(row, dict) else None
            skipped.append(f"{label} #{index} {name if name is not None else 'unknown'}")
    if not valid:
        raise ValueError("No verifiable directory entries")
    text = plain(term)
    if not yard:
        text = ALIASES.get(text, text).casefold()
        text = re.sub(r"\b(steer|heifer|cow|lamb)s\b", r"\1", text)

    # A discarded exact code must not turn into a different yard's name fragment.
    def exact(row):
        return text == str(row.get(key, "")).casefold() or text == plain(row.get(label))

    if any(exact(r) for r in rejected):
        raise ValueError("Cannot verify matching directory entry")
    matches = [r for r in valid if exact(r)]
    if not matches:
        if any(text in plain(r.get(label)) for r in rejected):
            raise ValueError("Cannot verify unique directory match")
        matches = [r for r in valid if text in plain(r[label])]
    if not matches and rejected:
        raise ValueError("Incomplete directory. Cannot verify selection")
    if len(matches) != 1:
        choices = ", ".join(r[label] for r in matches[:10])
        raise Invalid(f"Use one published {label} or {key}. Matches: {choices or 'none'}")
    item, = matches
    if yard:
        if not re.fullmatch("[A-Z]{3}", item[key]) or not item["state_id"]:
            raise ValueError("Unknown saleyard format")
    elif (type(item[key]) is not int or item["species_id"] not in ("Cattle", "Sheep")
          or item["indicator_units"] not in ("c/kg cwt", "c/kg lwt", "$/head")):
        raise ValueError("Unknown indicator format or unit")
    return item


def price(rows, indicator, yard, start, end, skipped=None):
    days = Counter(row["calendar_date"] for row in rows
                   if isinstance(row, dict) and isinstance(row.get("calendar_date"), str))
    by_day = {}
    for index, r in enumerate(rows, 1):
        try:
            day = date.fromisoformat(r["calendar_date"])
            if day.isoformat() != r["calendar_date"] or not start <= day <= end or days[r["calendar_date"]] > 1:
                raise ValueError("Unexpected report date")
            if (type(r["indicator_id"]) is not int or any(r[k] != indicator[k] for k in FIELDS)
                    or r.get("saleyard_id") != (yard["saleyard_id"] if yard else None)):
                raise ValueError("Indicator mismatch")
            head, value = r["head_count"], r["indicator_value"]
            if (type(head) not in (int, float) or not math.isfinite(head) or head != int(head) or head <= 0
                    or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", str(value))
                    or not math.isfinite(float(value)) or float(value) <= 0):
                raise ValueError("Missing or unexpected head count or price")
        except (ValueError, KeyError, TypeError, OverflowError):
            if skipped is None:
                raise
            label = r.get("calendar_date") if isinstance(r, dict) else None
            skipped.append(f"report #{index} {label or 'unknown date'}")
            continue
        by_day[day] = dict(calendar_date=day.isoformat(), **{k: r[k] for k in FIELDS},
                           indicator_value=str(value), head_count=int(head))
    if not by_day:
        raise ValueError("No verifiable observations")
    result = by_day[max(by_day)]
    if yard:
        result.update({k: yard[k] for k in ("saleyard_id", "saleyard_desc", "state_id")})
        if isinstance(yard.get("nrmr_desc"), str):
            result["nrmr_desc"] = yard["nrmr_desc"]
    return result


def note_skips(meta, skipped):
    if skipped:
        meta.update(skipped=len(skipped), skipped_rows=skipped, paging_complete=False)
        meta["note"] += f" Skipped {len(skipped)} rows: {', '.join(skipped)}. Coverage incomplete."


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("indicator", help="indicator ID, unique part of name or EYCI/WYCI/NYCI")
    parser.add_argument("--saleyard", help="saleyard ID or unique part of saleyard name")
    parser.add_argument("--date", help="YYYY-MM-DD, otherwise latest in preceding 14 days")
    parser.add_argument("--json", action="store_true")
    meta = provenance(BASE + "/indicator", OWNER)
    try:
        args = parser.parse_args(argv)
        if not plain(args.indicator) or (args.saleyard is not None and not plain(args.saleyard)):
            raise Invalid("Supply nonempty names")
        today = datetime.now(ZoneInfo("Australia/Brisbane")).date()
        start, end = today - timedelta(days=14), today - timedelta(days=1)
        if args.date is not None:
            try:
                start = end = date.fromisoformat(args.date)
            except ValueError:
                raise Invalid("Use YYYY-MM-DD")
            if start.isoformat() != args.date or end >= today:
                raise Invalid("Use YYYY-MM-DD before today AEST")
        skipped = []
        indicator = choose(args.indicator, skipped=skipped)
        yard = choose(args.saleyard, True, skipped) if args.saleyard else None
        query = dict(indicatorID=indicator["indicator_id"], fromDate=start, toDate=end)
        if yard:
            query["saleyardID"] = yard["saleyard_id"]
        url = BASE + ("/report/6?" if yard else "/report/5?") + urlencode(query)
        rows, disclaimer = fetch(url)
        if not isinstance(disclaimer, str) or not disclaimer.strip():
            raise ValueError("Missing report terms")
        if not rows:
            meta = provenance(url, OWNER, licence=TERMS, latest_data=None)
            meta.update(attribution=CREDIT, disclaimer=disclaimer, total=0, returned=0, paging_complete=True,
                        scope="saleyard" if yard else "overall", historical=args.date is not None, stale=None,
                        note="No prices listed. Market activity unknown. " + NOTE)
            note_skips(meta, skipped)
            return result_envelope([], meta)
        result = price(rows, indicator, yard, start, end, skipped)
        meta = provenance(url, OWNER, licence=TERMS, latest_data=result["calendar_date"])
        meta.update(attribution=CREDIT, disclaimer=disclaimer, note=NOTE, total=len(rows), returned=1,
                    paging_complete=True, scope="saleyard" if yard else "overall",
                    historical=args.date is not None,
                    stale=(today-date.fromisoformat(result["calendar_date"])).days > 3)
        note_skips(meta, skipped)
        return result_envelope([result], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify MLA indicator: {exc}", meta)


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        if not data["results"]:
            print(m["note"], CREDIT, m["source_url"], "retrieved", m["retrieved_at"], m["disclaimer"])
            return 0
        r, = data["results"]
        print(r["calendar_date"], "(older than 3 days)" if m["stale"] else "", r["indicator_desc"],
              r["indicator_value"], r["indicator_units"], "| head count", r["head_count"])
        print(m["scope"], r.get("saleyard_desc", ""), r.get("state_id", ""), r.get("saleyard_id", ""),
              "| 1 of", m["total"], "reported days")
        if r.get("nrmr_desc"):
            print("Region", r["nrmr_desc"])
        print(m["note"])
        print(CREDIT, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["disclaimer"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
