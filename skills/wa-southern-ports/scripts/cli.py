#!/usr/bin/env python3
"""Read Southern Ports shipping schedule calls at three WA ports."""
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Southern Ports Authority"
PAGE = "https://www.southernports.com.au/in-port/shipping-schedule"
API = "https://www.southernports.com.au/api/shipping-schedule"
TERMS = "https://www.southernports.com.au/terms-of-use"
LICENCE = "Copyright Southern Ports. All rights reserved. Personal, non-commercial use only."
AWST = timezone(timedelta(hours=8), "AWST")
PORTS = ("albany", "bunbury", "esperance")
STATES = {"due": "Due", "in-port": "In port", "at-anchor": "At anchor", "departed": "Departed"}
WARNING = ("Schedule update time unknown. Information subject to change. Times assumed AWST (UTC+8). "
           "Reported statuses and times only. No live tracking. Unsuitable for navigation.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--port", choices=PORTS)
    parser.add_argument("--vessel", help="part of a vessel name")
    parser.add_argument("--status", choices=STATES, help="published status")
    parser.add_argument("--page", type=int, default=1, help="1-based page of 25 calls")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.page < 1 or (args.vessel is not None and not plain(args.vessel)):
        raise InvalidInput("Use a positive page number and nonblank vessel name")
    return args


def label(value, optional=False):
    if optional and value in (None, ""):
        return None
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Invalid shipping schedule field")
    return value


def local(value):
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?", label(value)):
        raise ValueError("Unknown port clock format")
    return datetime.fromisoformat(value).replace(tzinfo=AWST)


def call(row):
    if (not isinstance(row, dict) or type(row["vesselId"]) is not int or row["portId"] not in PORTS
            or row["portName"] != row["portId"].title() or row["status"] not in STATES.values()):
        raise ValueError("Unexpected port, vessel or status")
    if not isinstance(row["commodities"], list):
        raise ValueError("Invalid commodity list")
    eta, etd = local(row["eta"]), local(row["etd"])
    if eta > etd:
        raise ValueError("ETA later than ETD")
    if row["berthing"] is not None:
        local(row["berthing"])
    return dict(vessel_id=row["vesselId"], vessel=label(row["vesselName"]), port=row["portName"],
                call_status=row["status"], eta=row["eta"], etd=row["etd"], berthing=row["berthing"],
                berth=label(row["berthNumber"], True), commodities=[label(v) for v in row["commodities"]],
                last_port=label(row["lastPort"], True), next_port=label(row["nextPort"], True))


def schedule(now):
    opts = dict(allowed_hosts={"www.southernports.com.au"}, timeout=15, max_bytes=1_000_000)
    page = nzfetch.fetch_text(PAGE, **opts, same_page=True)
    raw, = re.findall(r'inject-react="ShippingSchedule" data-props="([^"]+)"', page)
    props = json.loads(html.unescape(raw))
    data = nzfetch.fetch_json(API, **opts, same_page=True)
    if ("</html>" not in page or props["dataUrl"] != "/api/shipping-schedule"
            or props["selectedPort"] or set(data) != {"generatedAt", "vessels"}
            or not isinstance(data["vessels"], list)
            or data["vessels"] != props["vessels"]):
        raise ValueError("Incomplete or changing schedule. Website and feed must match")
    empty_page.no_next_page(page)
    if not data["vessels"]:
        empty_page.check(page)
    rows = [call(item) for item in data["vessels"]]
    keys = {(r["vessel_id"], r["port"], r["eta"]) for r in rows}
    if len(keys) != len(rows):
        raise ValueError("Duplicate call")
    recent = [local(r["etd"]) for r in rows if r["call_status"] == "Departed"]
    latest = max(recent, default=None)
    if latest and latest > now:
        raise ValueError("Future departure history")
    return rows, latest


def run(argv):
    meta = provenance(PAGE, OWNER, licence=LICENCE)
    try:
        args = arguments(argv)
        now = datetime.now(AWST)
        rows, latest = schedule(now)
        meta = provenance(PAGE, OWNER, licence=LICENCE, latest_data=latest.date().isoformat() if latest else None)
        meta.update(api_url=API, terms_url=TERMS, published_calls=len(rows), latest_departed_etd=latest.isoformat() if latest else None,
                    timezone="AWST (UTC+8) assumed", note=WARNING)
        if not rows:
            meta["note"] += " No calls listed. Check with the port for current movements."
        if latest and now - latest > timedelta(days=7):
            meta["note"] += " Latest departed ETD over seven days old. Schedule may be out of date."
        if args.port:
            rows = [r for r in rows if r["port"].lower() == args.port]
        if args.status:
            rows = [r for r in rows if r["call_status"] == STATES[args.status]]
        if args.vessel:
            rows = [r for r in rows if plain(args.vessel) in plain(r["vessel"])]
        start = (args.page - 1) * 25
        page = rows[start:start + 25]
        more = start + len(page) < len(rows)
        meta.update(matches=len(rows), page=args.page, returned=len(page), paging_finished=not more,
                    next_page=args.page + 1 if more else None)
        if not page and (meta["published_calls"] or args.page > 1):
            raise InvalidInput("No matching port calls on this page. Coverage outside this schedule unknown.")
        return result_envelope(page, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except (ValueError, KeyError, TypeError, nzfetch.UnexpectedReply) as exc:
        return error_envelope(6, f"Could not verify shipping schedule: {exc}", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, PAGE, "| retrieved", meta["retrieved_at"], "| latest departed ETD", meta["latest_departed_etd"])
        print(f'{meta["returned"]} of {meta["matches"]} matches. Next page {meta["next_page"] or "none"}.')
        print(meta["note"])
        for row in data["results"]:
            print(row["vessel"], row["port"], row["call_status"], "ETA", row["eta"], "ETD", row["etd"], sep=" | ")
            print("  Berthing", row["berthing"] or "unknown", "|", row["berth"] or "unknown",
                  "| commodities", ", ".join(row["commodities"]) or "unknown")
            print("  Last port", row["last_port"] or "unknown", "| next", row["next_port"] or "unknown")
        print(LICENCE, TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
