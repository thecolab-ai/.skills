#!/usr/bin/env python3
"""Read one timestamped Royal Melbourne Hospital ED dashboard snapshot."""
import argparse
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.thermh.org.au"
URL = "https://" + HOST + "/services/emergency/emergency-wait-times"
OWNER = "The Royal Melbourne Hospital"
ZONE = "Australia/Melbourne"
UTC = timezone.utc
MAX_AGE = 30
UPDATE_NOTE = ("Our dashboard data updates regularly and is subject to change "
               "depending on patient presentations.")
LABEL = "Estimated wait time to see a doctor"
STAMP = "Wait time updated at "
NOTICE = ("RMH guide for non-emergency or less urgent patients, from triage assessment to doctor. "
          "The sickest patients take priority. Do not delay care based on these figures. "
          "In an emergency call Triple Zero (000).")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


class Text(HTMLParser):
    """Keep distinct visible text nodes so a missing count cannot shift labels."""
    void = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.stack = []
        self.nodes = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"a", "link", "area"} and "next" in (attrs.get("rel") or "").casefold().split():
            raise ValueError("Paginated dashboard")
        if tag in self.void:
            return
        hidden = (tag in {"s", "strike", "del", "script", "template", "noscript", "style", "svg"}
                  or "hidden" in attrs or attrs.get("aria-hidden") == "true"
                  or {"hidden", "line-through", "invisible"} & set((attrs.get("class") or "").split())
                  or re.search(r"display\s*:\s*none|visibility\s*:\s*(?:collapse|hidden)|line-through",
                               attrs.get("style") or "", re.I))
        self.stack.append((tag, bool(hidden)))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        value = " ".join(data.split())
        if value and not any(hidden for _, hidden in self.stack):
            self.nodes.append(value)


def local_stamp(value):
    if not re.fullmatch(r"Wait time updated at [0-9]{1,2}:[0-5][0-9][ap]m on [0-9]{1,2} [A-Z][a-z]+ 20[0-9]{2}", value):
        raise ValueError("Missing or changed dashboard timestamp")
    wall = datetime.strptime(value[len(STAMP):], "%I:%M%p on %d %B %Y")
    zone = ZoneInfo(ZONE)
    local = wall.replace(tzinfo=zone)
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or nonexistent Melbourne time")
    return local


def parse(page):
    if "</html>" not in page or re.search(r"[?&]page=", page, re.I):
        raise ValueError("Incomplete or paginated dashboard")
    reader = Text()
    reader.feed(page)
    reader.close()
    nodes = reader.nodes
    if ("Wait times in Emergency" not in nodes
            or any(nodes.count(label) != 1 for label in (LABEL,
                                                  "Patients waiting", "Patients being treated"))
            or sum(v.startswith(STAMP) for v in nodes) != 1):
        raise ValueError("Missing or repeated dashboard labels")
    i = nodes.index(LABEL)
    if (i == 0 or nodes[i - 1] != UPDATE_NOTE
            or nodes[i + 7:i + 8] != ["Our wait-time dashboard is a guide only."]
            or nodes[i + 4:i + 7:2] != ["Patients waiting", "Patients being treated"]):
        raise ValueError("Unrecognised dashboard layout or extra notices")
    wait, stamp, waiting, _, treated = nodes[i + 1:i + 6]
    span = re.fullmatch(r"([0-9]{1,2}) hr ([0-5][0-9]) min - ([0-9]{1,2}) hr ([0-5][0-9]) min", wait)
    if not span or not all(re.fullmatch(r"[0-9]{1,4}", n) for n in (waiting, treated)):
        raise ValueError("Invalid wait duration or patient count")
    h1, m1, h2, m2 = map(int, span.groups())
    if (h1, m1) > (h2, m2):
        raise ValueError("Reversed wait range")
    return local_stamp(stamp), dict(estimated_wait=wait, patients_waiting=int(waiting),
                                    patients_being_treated=int(treated))


def now():
    return datetime.now(UTC)


def read_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=15, max_bytes=500000,
        expect_json=False)
    expected, target = urlsplit(url), urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != expected.netloc
            or target.path.removesuffix("/") != expected.path.removesuffix("/") or target.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def lookup(argv):
    meta = provenance(URL, OWNER, licence="Copyright The Royal Melbourne Hospital")
    meta.update(time_zone=ZONE, notice=NOTICE, maximum_age_minutes=MAX_AGE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    try:
        parser.parse_args(argv)
        page = read_page(URL)
        retrieved = now()
        meta["retrieved_at"] = retrieved.isoformat(timespec="seconds").replace("+00:00", "Z")
        updated, row = parse(page)
        meta["latest_data"] = updated.isoformat()
        age = retrieved - updated.astimezone(UTC)
        if age < timedelta(0):
            raise ValueError("Dashboard update in the future")
        if age > timedelta(minutes=MAX_AGE):
            meta["notice"] += " Snapshot over 30 minutes old. Current waits unknown."
        meta.update(total=1, returned=1, partial=False, paging_complete=True)
        return result_envelope([row], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Melbourne time zone data required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"RMH dashboard unavailable. {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify RMH figures. {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data))
    else:
        stream = sys.stderr if "error" in data else sys.stdout
        print(OWNER, URL, "retrieved", m["retrieved_at"], file=stream)
        print(m["notice"], file=stream)
        if "latest_data" in m:
            print("Wait time updated", m["latest_data"], ZONE, file=stream)
        if "error" in data:
            print(data["error"]["message"], file=stream)
        else:
            row, = data["results"]
            print(LABEL, row["estimated_wait"])
            print("Patients waiting", row["patients_waiting"], "being treated", row["patients_being_treated"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
