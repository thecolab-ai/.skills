---
name: nz-speedway
description: "Search upcoming New Zealand speedway race meetings by date, track, town, title or advertised class preview in SpeedwayHub NZ. Gives advertised dates, start times when shown and links to clubs via track pages. No results, ticket availability or live race status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "SpeedwayHub NZ"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://speedwayhub.nz/events"
  thecolab.allowed_domains: "speedwayhub.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ speedway meetings

Use the [SpeedwayHub NZ upcoming list](https://speedwayhub.nz/events).
Run from the repository root.

```bash
python3 skills/nz-speedway/scripts/cli.py --place Waikaraka --title Midget
python3 skills/nz-speedway/scripts/cli.py --class "Super Saloons" --json
python3 skills/nz-speedway/scripts/cli.py --place Oxford --title 'Grade Challenge' --json
python3 skills/nz-speedway/scripts/cli.py --on 2027-01-03 --place 'West Melton' --json
```

Search a track or town with `--place` and part of the meeting name with
`--title`. Use `--class` for one exact label in the card’s class
preview. Text filters ignore case, macrons, quotes and dash style. `--on` uses YYYY-MM-DD. Omit
filters for all listed dates from today, including any earlier times
today. Replace past example dates with ones in the current index.
Space requests at least one second apart as requested by robots.txt.

Quote the date, listed time if known, track, town, links and warning.
These are **unconfirmed directory listings**. Check with the club
before travelling. The index omits some times and does not establish
whether racing will proceed. Preserve TBC labels. Times are shown
as printed, assumed Pacific/Auckland. The `class_preview` may be empty or incomplete.
`additional_class_count` is the printed +N, otherwise null. A missing class
does not rule it out. No full class lists, results or alerts.

JSON includes the UTC retrieval time, source, listed count, past
exclusions and returned count. Disclose `partial`, `skipped_count` and
the names of skipped meetings. `meta.latest_data` is the latest verified
meeting date. Update time is unknown. A stale list with no remaining
dates, changed format or incomplete count exits 6. Invalid inputs and
no matches in a populated list exit 2. A page without meeting cards exits 6. Blocked requests and network failures exit 4 or 5.

© SpeedwayHub NZ. The [terms](https://speedwayhub.nz/terms) describe a
free unofficial directory based on club information. Dates can change
and listings may be incorrect. No open reuse licence found. Attribute
and link to SpeedwayHub. See [source notes](references/source-notes.md).
