---
name: hamilton-fitness-classes
description: "Look up weekly Waitai Gym group fitness and aqua classes in Hamilton, New Zealand by weekday or class name. Shows start times, durations and pool labels, without live availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "hamilton"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Hamilton City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.hamiltonpools.co.nz/waitaigym"
  thecolab.allowed_domains: "www.hamiltonpools.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hamilton Fitness Classes

Read the [Waitai Gym weekly timetable](https://www.hamiltonpools.co.nz/waitaigym)
for group fitness and aqua classes. This site refuses most cloud servers.
Run it from a home connection.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --day Tuesday --json
python3 scripts/cli.py --class-name "Aqua Fit" --json
```

Combine the filters if needed. Use a full weekday or three-letter abbreviation
and an exact class name from the table, ignoring case. “Lo and Go” matches
“Lo & Go”. A known class with no listing on a day gives
a no-match message. An unknown name gives an error.

Start times are Pacific/Auckland wall times. Durations in minutes come from
the class descriptions. Reformer Pilates lists separate instructor-led and
on-demand durations in `mode_duration_minutes`. Report both. The heading
value alone cannot identify any session’s duration. The timetable leaves
`session_mode` and `duration_minutes` unknown for these classes.
Use `meta.class_descriptions` for the council's published details, such as
water confidence requirements and ramp access. It is keyed by the original
names of matching classes where a description can be verified.
The pool key applies to aqua classes. Two classes
can share a start time. The council gives no effective date. Do not infer
holiday hours, cancellations, space available or bookings from this schedule.

The single page has no paging. `meta.total` counts readable weekly sessions
before filtering and `returned` counts matches. Check `partial`, `skipped`,
`skipped_count` and `incomplete_details` before using a result. Skips identify
unreadable rows, cells or individual class labels. Missing durations or pool labels are null.
Retrieval time is UTC. Errors use exit 2 for input, 4 for blocks or rate
limits, 5 for unavailable sources and 6 for unverifiable timetables.

© Hamilton City Council. All rights reserved. The [conditions of entry](https://www.hamiltonpools.co.nz/tandcs)
cover facility use. No open licence is stated. See [source notes](references/source-notes.md).

Hamilton Pools robots.txt allows the public timetable path.

A day with no matches on a complete timetable exits 0. If one intact table
is blank, matches from the other table carry a partial warning. Report the
affected class group. Two intact blank tables return no listed classes.
Broken layouts and searches where skipped entries could hide the only match exit 6.
