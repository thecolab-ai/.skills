#!/usr/bin/env python3
"""Find bankruptcy trustees in AFSA's public directory of professionals."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "services.afsa.gov.au"
BASE = "https://" + HOST + "/insolvency-dashboard/practitioner/public/"
URL = BASE + "registered-trustee/search"
API = URL + "/draw?draw=1&start=0&length=1000&name=&firmName=&district="
OWNER = "Australian Financial Security Authority"
CREDIT = ("© Commonwealth of Australia. AFSA directory footer CC BY 4.0 except Coat of Arms and as noted. "
          "Selected fields, filtered and dates reformatted. Check AFSA reuse terms.")
NOTE = ("Register update date unknown. Includes suspended entries. Check the profile for conditions "
        "and suspensions. Listing alone does not establish authority to act. Dates have no time zone.")
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")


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


def label(value):
    if isinstance(value, str) and value.strip() and not re.search(r"[<>\ufffd]", value):
        return " ".join(value.split())
    return None


def number(item):
    key = item.get("number") if isinstance(item, dict) else None
    return key if type(key) is int and key > 0 else None


def directory(data):
    if (not isinstance(data, dict) or data.get("error") or data.get("draw") != 1
            or type(data.get("recordsTotal")) is not int or type(data.get("recordsFiltered")) is not int
            or not isinstance(data.get("data"), list) or not 0 <= data["recordsTotal"] <= 1000
            or data["recordsTotal"] != data["recordsFiltered"] or len(data["data"]) != data["recordsTotal"]):
        raise ValueError("Incomplete AFSA directory or unexpected page totals")
    items = data["data"]
    counts = Counter(number(i) for i in items)
    rows, skipped = [], []
    latest_day = datetime.now(timezone(timedelta(hours=11))).date().isoformat()
    for pos, item in enumerate(items, 1):
        key = number(item)
        if key is None:
            skipped.append(f"row {pos}: invalid registration number")
            continue
        if counts[key] != 1 or item.get("registrationType") != "Registered Trustee" or not label(item.get("name")):
            skipped.append(f"row {pos} number {key}: duplicate or unreadable trustee")
            continue
        state = item.get("primaryOperatingDistrict")
        try:
            first = date.fromisoformat(item["firstRegisteredDate"]).isoformat()
            if first != item["firstRegisteredDate"] or first > latest_day:
                first = None
        except (ValueError, KeyError, TypeError):
            first = None
        values = dict(firm=label(item.get("firmName")), state=state if state in STATES else None,
                      practitioner_status=label(item.get("registrationStatus")), first_registered=first)
        rows.append(dict(number=key, name=label(item["name"]), **values,
                         unknown_fields=[k for k, v in values.items() if v is None],
                         profile_url=f"{BASE}view/{key}?source=registered-trustee"))
    if items and not rows:
        raise ValueError("No verifiable AFSA trustee entries")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--firm", help="Part of the trustee firm name")
    parser.add_argument("--name", help="Part of the name as listed")
    parser.add_argument("--number", help="Trustee registration number")
    parser.add_argument("--state", choices=STATES, type=str.upper, help="Primary operating district")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=CREDIT)

    try:
        args = parser.parse_args(argv)
        if not any((args.name, args.firm, args.number, args.state)):
            raise Invalid("Supply --name, --firm, --number or --state")
        if args.number is not None and not re.fullmatch("[1-9][0-9]{0,9}", args.number):
            raise Invalid("Supply an exact positive registration number")
        filters = {}
        for field in ("firm", "name"):
            raw = getattr(args, field)
            if raw is not None:
                if not plain(label(raw)):
                    raise Invalid("Supply non-blank search text")
                filters[field] = plain(label(raw))

        data = empty_page.no_error(nzfetch.fetch_json(API, allowed_hosts=[HOST], timeout=25, max_bytes=5000000, same_page=True))
        rows, skipped = directory(data)
        selected = []
        for r in rows:
            if args.number and str(r["number"]) != args.number:
                continue
            if args.state and r["state"] and r["state"] != args.state:
                continue
            if any(r[k] and query not in plain(r[k]) for k, query in filters.items()):
                continue
            if (args.state and not r["state"]) or (args.firm and not r["firm"]):
                skipped.append(f"number {r['number']}: missing filter field")
                continue
            selected.append(r)
        info = meta()
        info.update(total=data["recordsTotal"], returned=len(selected), paging_complete=True,
                    data_url=API, skipped_count=len(skipped), skipped=skipped, note=NOTE,
                    partial=bool(skipped or any(r["unknown_fields"] for r in selected)))
        if not data["data"]:
            info["note"] += " The source lists no trustees."
        elif not selected:
            return error_envelope(6 if skipped else 2, "No verified match in partial register" if skipped
                                  else "No matching trustee listed", info)
        return result_envelope(selected, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "entries. One page.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["number"], r["name"], r["firm"] or "firm unknown", r["state"] or "state unknown", sep=" | ")
            print("First registered", r["first_registered"] or "unknown", "| status",
                  r["practitioner_status"] or "unknown", r["profile_url"])
        print(CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
