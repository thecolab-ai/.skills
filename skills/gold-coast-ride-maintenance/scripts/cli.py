#!/usr/bin/env python3
"""Read the selected date on a Gold Coast ride maintenance schedule."""
import argparse
import unicodedata
import html
import json
import re
import sys
from urllib.parse import urlsplit
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope

PUBLISHER = "Village Roadshow Theme Parks"
AEST = timezone(timedelta(hours=10))
PARKS = {
    "movieworld": "https://movieworld.com.au/park-info/maintenance-schedule",
    "seaworld": "https://seaworld.com.au/park-info/maintenance-schedule",
    "wetnwild": "https://wetnwild.com.au/park-info/maintenance-schedule",
}
URL = PARKS["movieworld"]
NOTE = ("Schedule dates use Queensland AEST (UTC+10). Update time unknown. "
        "Weather closures may count as maintenance. A green tick does not establish that the "
        "park or ride is open now. Actual operation and queue access unknown.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse(source, url, now):
    body = re.sub(r"<(script|style|svg)\b.*?</\1>|<!--.*?-->", "", source, flags=re.S)
    if (f'<link rel="canonical" href="{url}"' not in body or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?=\s|["'])|next(?=[\s/>]))""", body, re.I)
            or not body.rstrip().endswith("</html>") or "\ufffd" in body):
        raise ValueError("unverified park, pagination or incomplete response")
    date_input, = re.findall(r'<input type="date" id="dateInput" [^>]*value="([^"]+)"', body)
    active, = re.findall(r'_isActive" data-date="([^"]+)"', body)
    printed, = re.findall(r'_smallScreenSelectedDate">([^<]+)</h3>', body)
    selected = date.fromisoformat(active)
    # The server can still select the UTC day after midnight in Queensland.
    if (date_input != active or active != selected.isoformat()
            or selected not in (now.date(), now.astimezone(timezone.utc).date())
            or printed != selected.strftime("%A, %B ") + str(selected.day)):
        raise ValueError(f"selected date {active} unconfirmed for Queensland today {now.date()}")
    ticks, = re.findall(r'_operational">([0-9]+) attractions operational</p>', body)
    alerts, = re.findall(r'_maintenance">([0-9]+) rides under maintenance today</p>', body)
    count, flagged = int(ticks), int(alerts)
    if (count + flagged != body.count('_attraction"')
            or body.count('_greenTick"') != count or body.count('_underMaintenance"') != flagged):
        raise ValueError("missing marker or mismatched summary")
    items = re.split(r'<div class="[-\w]+_nameStatus">', body)[1:]
    if not count + flagged and re.search(r"unavailable|unable to load|failed to load|\berror\b", body, re.I):
        raise ValueError("Schedule unavailable")
    if len(items) != count + flagged:
        raise ValueError("incomplete attraction list")
    result, skipped = [], []
    for pos, item in enumerate(items, 1):
        label = re.match(r"<p>([^<]+)</p>", item)
        name = html.unescape(label[1]).strip() if label else ""
        if not name:
            skipped.append(f"attraction {pos} (missing name)")
            continue
        markup = item[label.end():]
        alert = re.match(r'<div class="[-\w]+_underMaintenance"><p>([^<]+)</p></div></div>'
                         r'(?:<p class="[-\w]+_maintenanceMessage">([^<]*)</p>)?</div>', markup)
        tick = re.match(r'<span class="[-\w]+_icon"><span class="[-\w]+_greenTick"></span></span></div></div>', markup)
        reason = html.unescape(alert[1]).strip() if alert else None
        if not (reason or tick):
            skipped.append(f"attraction {pos} ({name}, unreadable marker)")
            continue
        row = dict(attraction=name, green_tick=bool(tick), notice=reason)
        if alert and alert[2]:
            row["maintenance_message"] = html.unescape(alert[2]).strip()
        result.append(row)
    if items and not result:
        raise ValueError("no readable attractions")
    if len({r["attraction"] for r in result}) != len(result):
        raise ValueError("repeated attractions")
    return result, count, flagged, selected, skipped


def ride_name(value):
    return " ".join(re.sub(r"[!:]", " ", plain(value)).split())


def search(args):
    url = PARKS[args.park]
    query = plain(args.ride) if args.ride is not None else None
    if query == "":
        raise InputError("enter part of an attraction name")
    source = fetch_text(url, allowed_hosts={args.park + ".com.au"}, max_bytes=5500000, timeout=15)
    now = datetime.now(AEST)
    today = now.date()
    rows, ticks, alerts, selected, skipped = parse(source, url, now)
    notices = [r for r in rows if r["notice"]]
    result = dict(park=args.park, operational_count=ticks, maintenance_count=alerts)
    note = NOTE
    if skipped:
        note += f" Skipped {len(skipped)}: " + ", ".join(skipped) + ". Schedule details incomplete."
    if query and rows:
        relaxed = ride_name(args.ride)
        matches = [r for r in rows if query in plain(r["attraction"])
                   or (relaxed and relaxed in ride_name(r["attraction"]))]
        if not matches and skipped:
            raise ValueError("Cannot verify a match. " + note)
        if not matches:
            raise InputError(f"No matching attraction on the {selected} schedule. Actual operation unknown.")
        result["matches"] = matches
    else:
        result["notices"] = notices
    if selected != today:
        note = (f"Today's schedule ({today}) is unknown. All counts and markers below "
                f"are for yesterday ({selected}) only. " + note)
    meta = provenance(url, PUBLISHER, licence="Copyright Village Roadshow Theme Parks. Restricted personal use.",
                      latest_data=selected.isoformat(), retrieved_at=now.isoformat())
    meta.update(source_rows=ticks + alerts, skipped=skipped, skipped_count=len(skipped),
                returned=1, attractions_shown=len(result.get("matches", notices)),
                queensland_today=today.isoformat(), today_confirmed=selected == today,
                complete=selected == today and not skipped, note=note)
    if not rows:
        meta.update(returned=0, complete=False, note=note + " No attractions listed. Check with the park before visiting.")
        return result_envelope([], meta)
    return result_envelope([result], meta)


def display(payload):
    meta = payload["meta"]
    print(PUBLISHER, meta["latest_data"], "| retrieved", meta["retrieved_at"], meta["source_url"])
    print(meta["note"])
    if not payload["results"]:
        return
    park = payload["results"][0]
    print("Schedule shows", park["operational_count"], "operational and", park["maintenance_count"],
          "under maintenance |", meta["attractions_shown"], "attractions shown of", meta["source_rows"])
    for row in park.get("matches", park.get("notices")):
        print(row["attraction"], "|", row["notice"] or "green tick", row.get("maintenance_message", ""))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("park", type=lambda name: plain(name).replace(" ", ""), choices=PARKS)
    parser.add_argument("--ride", help="part of the name of a ride or attraction")
    parser.add_argument("--json", action="store_true")
    machine = "--json" in argv
    retry = None
    args = argparse.Namespace()
    try:
        payload = search(parser.parse_args(argv, namespace=args))
        if machine:
            print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
        else:
            display(payload)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"maintenance schedule error: {exc}"
    if machine:
        url = PARKS.get(getattr(args, "park", None), URL)
        print(json.dumps(error_envelope(code, message, provenance(url, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
