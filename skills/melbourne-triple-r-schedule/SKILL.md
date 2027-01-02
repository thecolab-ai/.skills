---
name: melbourne-triple-r-schedule
description: "Look up Melbourne, Australia station Triple R 102.7 FM by broadcast date for show titles, presenter credits, start and end times and episode or programme links. Includes after-midnight slots. No live playback or track lists."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Triple R Broadcasters Ltd"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.rrr.org.au/explore/schedule"
  thecolab.allowed_domains: "www.rrr.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Triple R Melbourne broadcast schedule

Run from the skill folder with Python 3.10+, Melbourne time zone data and network access.

```sh
python3 scripts/cli.py 2026-12-25
python3 scripts/cli.py 2026-12-20 --json
```

Supply the [Triple R schedule](https://www.rrr.org.au/explore/schedule)
date as YYYY-MM-DD. A broadcast day runs from 6 am Melbourne time until
6 am the following morning. For 2 am on Sunday, use Saturday's date.

- Quote the show title, local start and end with date and offset, programme
  or episode URL, broadcast date and UTC retrieval time. The optional
  `presenter` is the published “Presented by” credit for the slot. A null
  credit means unknown. A credit cannot confirm who actually hosted.
  Future schedules may reflect a regular timetable. No confirmation of actual broadcasts,
  playback availability or playlist contents.
- Report totals, skipped slot numbers, titles from `skipped_titles` when
  available and gaps. One page covers one broadcast date.
  Missing or inconsistent times, including nonexistent
  local times at clock changes, can leave the result partial.
- Exit 2 means invalid input, 3 missing time zone data, 4 blocked,
  5 unavailable and 6 no verifiable schedule or unexpected format.

Triple R Broadcasters Ltd [disclaims responsibility for completeness and
accuracy](https://www.rrr.org.au/about-us/disclaimer). Use may be logged
and the conditions warn against unauthorised use. No open reuse licence
identified. See [source notes](references/source-notes.md).

A dated, complete day with an empty timeslot list exits 0. This leaves a coverage gap. Missing or unreadable slots are errors.
