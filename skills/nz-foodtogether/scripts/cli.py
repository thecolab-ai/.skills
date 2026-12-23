#!/usr/bin/env python3
"""Find Foodtogether NZ pickup hubs and published produce box prices."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
import math
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SITE = "https://foodtogether.co.nz/"
FEED = "https://foodtogether-site.white-disk-c45b.workers.dev/hubs"
LABELS = {"open": "Taking new members", "paused": "Not taking orders right now",
          "full": "Full, waitlist open", "soon": "Opening soon", "break": "On a break"}
WARNING = ("Usual schedules only. Check the site notice, breaks and invitation restrictions. "
           "Actual ordering, price at collection and next pickup are unconfirmed. "
           "Return labels may omit the year.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def string(value, optional=False):
    if optional and value in ("", None):
        return None
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or invalid directory field")
    return value.strip()


def notice(page):
    if (FEED.removesuffix("/hubs") not in page or "viaFast('/hubs')" not in page
            or "GST included" not in page or "</html>" not in page):
        raise ValueError("Foodtogether finder or price terms changed")
    if 'class="notice"' not in page and 'id="news-open"' not in page:
        return None
    found = re.findall(r'<div class="notice" role="note">\s*<div class="wrap">(.*?)<button[^>]+id="news-open"', page, re.S)
    if len(found) != 1:
        raise ValueError("Cannot verify site notice")
    return string(" ".join(html.unescape(re.sub("<[^>]+>", " ", found[0])).split()))


def hub(record):
    code = string(record["id"])
    state = string(record["status"])
    invited = record["invite"]
    ordering = record["ordering"]
    if (not re.fullmatch("[a-z0-9-]+", code) or state not in LABELS or type(invited) is not bool
            or ordering not in ("members", "coordinator") or not isinstance(record["boxes"], list)):
        raise ValueError("Unknown hub format or status")
    label = LABELS[state]
    if invited and state not in ("break", "paused"):
        label = "By invitation"
    postcode = string(record["postcode"], optional=True)
    if postcode and not re.fullmatch("[0-9]{4}", postcode):
        raise ValueError("Invalid postcode")
    boxes = []
    for item in record["boxes"]:
        price = item["price"]
        if type(price) not in (int, float) or not math.isfinite(price) or price <= 0:
            raise ValueError("Invalid box price")
        boxes.append(dict(name=string(item["name"]), price_nzd=price))
    return dict(name=string(record["name"]), suburb=string(record["suburb"], optional=True),
                market=string(record["market"]), postcode=postcode, hub_url=SITE + "#hub-" + code,
                pickup=string(record["pickup"], optional=True),
                order_by=string(record["orderBy"], optional=True),
                by_invitation=invited, directory_label=label,
                through_coordinator=ordering == "coordinator",
                back=string(record.get("back"), optional=state != "break"),
                last_before_break=string(record.get("lastBefore"), optional=True), boxes=boxes or None)


def fetch():
    page = nzfetch.fetch_text(SITE, timeout=10, max_bytes=600_000, allowed_hosts={"foodtogether.co.nz"})
    banner = notice(page)
    data = nzfetch.fetch_json(FEED, timeout=10, max_bytes=500_000,
                              allowed_hosts={"foodtogether-site.white-disk-c45b.workers.dev"})
    if (not isinstance(data, dict) or set(data) != {"markets", "hubs", "updated"}
            or not isinstance(data["hubs"], list) or not data["hubs"] or not isinstance(data["markets"], list)):
        raise ValueError("Changed, paged or empty hub directory")
    stamp = string(data["updated"])
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > datetime.now(timezone.utc):
        raise ValueError("Future or undated directory")
    stale = datetime.now(timezone.utc) - updated > timedelta(days=14)
    rows = [hub(record) for record in data["hubs"]]
    if (len({row["hub_url"] for row in rows}) != len(rows)
            or set(data["markets"]) != {row["market"] for row in rows}):
        raise ValueError("Duplicate hub or incomplete market list")
    return stamp, banner, stale, rows


def display(result):
    meta = result["meta"]
    print("Site notice", meta["site_notice"] or "none found")
    print(meta["warning"])
    print(f'{meta["total"]} of {meta["scanned"]} hubs in one feed, times Pacific/Auckland, NZD incl GST')
    for row in result["results"]:
        print(row["name"], row["market"], row["postcode"] or "postcode unknown", row["hub_url"], sep=" — ")
        labels = [row["directory_label"]]
        if row["by_invitation"] and labels[0] != "By invitation":
            labels.append("invitation only")
        labels.append("through coordinator" if row["through_coordinator"] else "member ordering")
        print(" — ".join(labels))
        if row["back"]:
            print("Back", row["back"])
        if row["last_before_break"]:
            print("Last before break", row["last_before_break"])
        print("Usual pickup", row["pickup"] or "unknown", "— order by", row["order_by"] or "unknown")
        print(", ".join(f'{b["name"]} ${b["price_nzd"]:.2f}' for b in row["boxes"] or []) or "Boxes unknown")
    print("Foodtogether Aotearoa", FEED, "updated", meta["latest_data"], "retrieved", meta["retrieved_at"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", help="hub name, suburb, market or postcode")
    parser.add_argument("--json", action="store_true")

    def meta(date=None):
        return provenance(FEED, "Foodtogether Aotearoa", latest_data=date)

    try:
        args = parser.parse_args(argv)
        term = fold(args.place.strip())
        if not any(c.isalnum() for c in term):
            raise InputError("Supply a place or postcode")
        stamp, banner, stale, rows = fetch()
        matches = [row for row in rows if term == row["postcode"] or any(
            term in fold(row[k] or "") for k in ("name", "suburb", "market"))]
        if not matches:
            raise InputError("No matching hub. Postcodes may be missing. Try the town or market.")
        warning = ("Stale directory over 14 days old. " if stale else "") + WARNING
        result = result_envelope(matches, dict(meta(stamp), site_url=SITE, site_notice=banner, stale=stale,
                                                warning=warning, total=len(matches), scanned=len(rows),
                                                paging_complete=True, time_zone="Pacific/Auckland",
                                                currency="NZD", gst="included"))
    except InputError as exc:
        result = error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", meta())
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        result = error_envelope(6, f"Invalid Foodtogether data: {exc}", meta())
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], FEED, file=sys.stderr)
    else:
        display(result)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
