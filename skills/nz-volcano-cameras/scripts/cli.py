#!/usr/bin/env python3
"""Find the latest GeoNet volcano camera pictures and when they were taken."""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin

from answer import Invalid, Parser, choose, fold, main as run, need, nzfetch, page, positive, skips

HOST = "images.geonet.org.nz"
BASE = "https://images.geonet.org.nz/volcano/cameras/"
ALL = BASE + "all.json"
SITE = "https://www.geonet.org.nz/volcano/cameras"
SOURCE = {
    "source_url": SITE,
    "publisher": "GeoNet",
    "licence": "CC BY 3.0 New Zealand. Credit GeoNet and its sponsors: https://www.geonet.org.nz/policy",
}
ZONES = {"NZDT": timezone(timedelta(hours=13)), "NZST": timezone(timedelta(hours=12))}
TAKEN = re.compile(r"\s*(\d{1,2}:\d{2} [ap]m) \((NZDT|NZST)\) (\d{1,2} [A-Z][a-z]{2} \d{4})\s*")
OLD = 60  # minutes; pictures normally arrive every 10


def fetch(url):
    # The service labels its JSON as a plain download, so the text is checked here instead.
    text = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=20)
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError("the camera service did not answer with JSON") from None


def taken(text):
    found = TAKEN.fullmatch(str(text))
    if not found:
        raise ValueError(f"unreadable picture time {text!r}")
    return datetime.strptime(f"{found[3]} {found[1]}", "%d %b %Y %I:%M %p").replace(tzinfo=ZONES[found[2]])


def link(path):
    if not isinstance(path, str) or not re.fullmatch(r"(?:latest|images)/[\w.\-]+\.jpg", path):
        raise ValueError(f"unexpected picture address {path!r}")
    return urljoin(BASE, path)


def age(when, now):
    return round((now - when).total_seconds() / 60)


def cameras(now):
    groups = fetch(ALL)
    need(isinstance(groups, list) and groups and all(isinstance(group, dict) and isinstance(group.get("features"), list) for group in groups), "the camera list is empty")
    rows, skipped, lost = {}, [], {}
    for item in (item for group in groups for item in group["features"]):
        if not isinstance(item, dict) or item.get("id") in rows:
            continue
        name = item.get("id") or "camera without an id"
        try:
            facts, where = item["properties"], item["geometry"]["coordinates"]
            when = taken(facts["latest-timestamp"])
            if when > now + timedelta(minutes=5):
                raise ValueError(f"its picture time {when.isoformat()} is in the future")
            north, east = where
            if not (-60 < north < 0 and 100 < abs(east) <= 180):
                raise ValueError(f"unexpected position {where!r}")
            rows[item["id"]] = {
                "camera_id": item["id"], "title": facts["title"], "volcanoes": item["volcano-title"], "taken_at": when.isoformat(), "minutes_old": age(when, now),
                "image_url": link(facts["latest-image-large"]), "medium_url": link(facts["latest-image-medium"]), "thumbnail_url": link(facts["latest-image-thumb"]),
                "page_url": f"{SITE}/{item['id']}", "latitude": north, "longitude": east, "camera_height_m": facts.get("height"), "view_direction_degrees": facts.get("azimuth")}
        except (KeyError, TypeError, ValueError) as exc:
            entry = {"record": name, "reason": str(exc) if isinstance(exc, ValueError) else f"missing field {exc}"}
            if entry not in skipped:
                skipped.append(entry)
            if isinstance(item.get("id"), str):
                title, seen = (item.get("properties") or {}).get("title"), item.get("volcano-title")
                lost[item["id"]] = {"camera_id": item["id"], "title": title if isinstance(title, str) else item["id"],
                                    "volcanoes": [one for one in seen if isinstance(one, str)] if isinstance(seen, list) else []}
    need(rows, "no camera on the list could be read")
    return list(rows.values()), skipped, [row for name, row in lost.items() if name not in rows]


def instant(row):
    """Local times repeat when daylight saving ends, so order pictures by the real moment."""
    return datetime.fromisoformat(row["taken_at"])


def pick(rows, wanted, one_camera):
    """Cameras whose id, title or volcano name matches. "Mt Ruapehu" and "Mount Ruapehu" both find Ruapehu.
    Some camera ids are also volcano names: history reads those as the camera, latest as the volcano."""
    asked = re.sub(r"^(?:mt\.?|mount)\s+|\s+(?:volcano|maunga)$", "", fold(wanted))
    exact = [row for row in rows if fold(row["camera_id"]) == asked]
    volcano = [row for row in rows if any(fold(name) == asked for name in row["volcanoes"])]
    if exact and (one_camera or not volcano):
        return exact
    names = [name for row in rows for name in (row["title"], *row["volcanoes"])]
    found = choose(asked or wanted, names, "Volcano or camera")
    return [row for row in rows if {row["title"], *row["volcanoes"]} & set(found)]


def work(args):
    now = datetime.now(timezone.utc)
    rows, skipped, lost = cameras(now)
    notes = []
    chosen = pick([*rows, *lost], args.name, args.command == "history") if args.name else rows
    if len(chosen) == 1 or args.command == "latest":
        unread = [row["title"] for row in chosen if row in lost]
        chosen = [row for row in chosen if row not in lost]
        need(chosen, f"GeoNet lists this camera but its record could not be read: {'; '.join(unread)}")
    if args.command == "latest":
        old = [f"{row['title']} ({row['taken_at'][:16].replace('T', ' ')})" for row in chosen if row["minutes_old"] > OLD]
        if old:
            notes.append(f"The newest picture is more than an hour old for: {'; '.join(old)}.")
        notes.append("image_url always shows the newest picture, so it can change after this answer. Use history for links that stay with one picture.")
        return chosen, {"latest_data": max(chosen, key=instant)["taken_at"], "matched": len(chosen), "returned": len(chosen), "truncated": False, **skips(skipped), "notes": notes}
    if len(chosen) != 1:
        raise Invalid(f"{args.name!r} matches {len(chosen)} cameras. Use one id: {', '.join(row['camera_id'] for row in chosen)}")
    camera = chosen[0]
    data = fetch(f"{BASE}images/{camera['camera_id']}.json")
    need(isinstance(data, dict) and data.get("id") == camera["camera_id"] and isinstance(data.get("images"), list), "the picture list is missing or for another camera")
    pictures, skipped = [], []
    for entry in data["images"]:
        try:
            large, small, stamp = entry
            when = taken(stamp)
            pictures.append({"camera_id": camera["camera_id"], "title": camera["title"], "taken_at": when.isoformat(), "minutes_old": age(when, now),
                             "image_url": link(large), "thumbnail_url": link(small)})
        except (TypeError, ValueError) as exc:
            skipped.append({"record": str(entry)[:120], "reason": str(exc)})
    need(pictures or skipped or data["images"] == [], "the picture list could not be read")
    pictures.sort(key=instant, reverse=True)
    if not pictures:
        notes.append("The camera service lists no recent pictures for this camera.")
    elif pictures[0]["minutes_old"] > OLD:
        notes.append("The newest picture is more than an hour old.")
    shown, counts = page(pictures, args.limit)
    return shown, {"source_url": camera["page_url"], "latest_data": pictures[0]["taken_at"] if pictures else None, "oldest_listed": pictures[-1]["taken_at"] if pictures else None,
                   **counts, **skips(skipped), "notes": notes}


def line(row):
    zone = "NZDT" if row["taken_at"].endswith("+13:00") else "NZST"
    return f"{row['title']} ({row['camera_id']})  taken {row['taken_at'][:16].replace('T', ' ')} {zone}, {row['minutes_old']} min ago  {row['image_url']}"


def parser():
    top = Parser(description=__doc__)
    sub = top.add_subparsers(dest="command", required=True)
    latest = sub.add_parser("latest", help="the newest picture from each camera")
    latest.add_argument("name", nargs="?", help="volcano, camera id or part of a camera title (default all)")
    past = sub.add_parser("history", help="recent pictures from one camera, newest first")
    past.add_argument("name", help="camera id, such as ruapehunorth, or a name that fits one camera")
    past.add_argument("--limit", type=positive, default=12, help="most pictures to list (default 12)")
    for command in (latest, past):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def main(argv):
    return run(argv, parser(), work, line, SOURCE)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
