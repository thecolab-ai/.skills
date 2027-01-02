---
name: gold-coast-dreamworld-hours
description: "Check posted opening, closing and last entry times for Dreamworld and WhiteWater World on the Gold Coast in Queensland, Australia. Returns each park’s scheduled hours or closure by date, including holidays. Excludes rides, events, tickets and live operating status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "gold-coast"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Dreamworld"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.dreamworld.com.au/park-information/park-calendar/"
  thecolab.allowed_domains: "www.dreamworld.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dreamworld and WhiteWater World hours

Run from the skill folder. No date means today in Queensland. To read a
range, use YYYY-MM-DD and an inclusive `--through` date, up to 31 days.

~~~bash
python3 scripts/cli.py 2027-01-02 --through 2027-01-03 --json
python3 scripts/cli.py
~~~

Give each park's own schedule and last entry, in Queensland AEST
(UTC+10:00 all year). JSON times use 24-hour HH:MM. A published closure
has `scheduled_open: false` and null times. The schedule can change.
Never infer current operation, ticket access, ride hours or event times.

Use the [park calendar](https://www.dreamworld.com.au/park-information/park-calendar/),
the calendar date, page modification date (`latest_data`) and UTC retrieval
time. The hours have no separate revision date. Flag past dates.
`total` covers both calendars on one page. Report `returned`, each
park's `coverage`, and any partial result, skipped record or unknown
park date. Coverage may end on different days. Never treat missing
hours as a closure.

Invalid input or no matching dates in a populated calendar exits 2, blocked access 4, network
failure 5, and changed, expired or inconclusive data 6.

© Coast Entertainment Operations Limited. Dreamworld's
[copyright and disclaimer](https://www.dreamworld.com.au/copyright-and-disclaimer/)
allows non-commercial use. Commercial use requires permission. It does
not guarantee currency or accuracy. See [terms and conditions](https://www.dreamworld.com.au/terms-and-conditions/)
and [source notes](references/source-notes.md).

Two intact empty schedules return no hours and leave opening status unknown.
An expired calendar is skipped when the other park supplies verifiable hours.
