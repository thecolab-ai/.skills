---
name: nz-les-mills
description: "Check the Les Mills New Zealand group fitness timetable by club, local day and class name. Returns start times, duration, room, class names and listed instructors. No bookings, space counts or confirmation the club is open."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Les Mills New Zealand"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.lesmills.co.nz/timetable"
  thecolab.allowed_domains: "www.lesmills.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Les Mills NZ group fitness

Use the [public timetable](https://www.lesmills.co.nz/timetable) for a
personal, non-commercial lookup. The [conditions of use](https://www.lesmills.co.nz/conditions-of-use)
permit viewing and a single personal, non-commercial download. Respect
copyright and attribution. Do not reproduce, adapt or redistribute the content
without permission.

```bash
python3 skills/nz-les-mills/scripts/cli.py "Auckland City"
python3 skills/nz-les-mills/scripts/cli.py Christchurch --search pump --json
python3 skills/nz-les-mills/scripts/cli.py Dunedin --date tomorrow
```

Use a full club name ignoring case. Unknown names return the listed clubs.
Choose `--date today` (default), `tomorrow` or YYYY-MM-DD through eight days
ahead in Pacific/Auckland time. Filter displayed class names by substring
with `--search`. Spaces, dashes, accents and quotes are ignored, so
`--search "body pump"` also finds BODYPUMP. Check that the requested date
is covered by the published timetable. Include warnings about shifted dates
or skipped cards and clubs. A blank room is unknown.

Report local start times in 24-hour format, duration in minutes, room
and full class name including any VIRTUAL label. Earlier starts on the day
are included. Quote `main_instructor` and `secondary_instructor` as listed,
including virtual placeholders. Null means unknown. The timetable cannot
confirm who will teach, opening, holiday access, cancellations, space or
booking status.

JSON gives the timetable URL, UTC retrieval time, first and last
(`latest_data`) timetable dates, total source cards, distinct listings
and matching count. Identical public rows are grouped with `source_cards`.
Coverage is partial because the feed supplies no independent total or
update timestamp. See [source notes](references/source-notes.md).

A verified empty listing exits 0. A filter miss on a populated list still exits 2.
