---
name: sa-wallis-cinemas
description: "Find Wallis cinema movie sessions by film, day or venue in South Australia and Mildura, Victoria. Read listed local start times and session features. No bookings, prices or seat availability."
license: MIT
compatibility: "Requires Python 3.10+, system time zone data and network access for live data"
metadata:
  thecolab.category: "entertainment"
  thecolab.source_owner: "Wallis Entertainment"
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
  thecolab.source_url: "https://wallis.com.au/sessions/"
  thecolab.allowed_domains: "wallis.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wallis cinema sessions

Read one [Wallis day page](https://wallis.com.au/sessions/) for South Australia
and Mildura, Victoria. Some cloud requests time out. Run from a home connection
if necessary.

```bash
python3 scripts/cli.py --day 1 --cinema Piccadilly
python3 scripts/cli.py --day 1 --cinema Mildura --json
python3 scripts/cli.py --day 3 --cinema Glenelg --film Avengers --json
```

Choose `--day` from 0 (today, the default) through 6, relative to Adelaide.
Cinemas are Glenelg, Mitcham, Mt Barker, Noarlunga, Piccadilly and Mildura.
Use an exact cinema name or a film title substring, ignoring case. Omit both
to see all published sessions on the page. A film may leave the schedule.
The site can remove earlier sessions, including all of today's sessions.
When Wallis explicitly lists no more films for the selected day, the command
succeeds with zero results and the notice in `meta.note`, even with filters.
This does not establish that a cinema is closed.

Each start time is a 24-hour local clock, assumed Australia/Adelaide in SA
and Australia/Melbourne in Mildura, including daylight saving when applicable.
Report the listed date and zone with each time. Feature labels come from
the site's icons. A missing label means unknown. No ticket links are followed.

JSON `meta` contains the source, UTC retrieval time, listed date (`latest_data`),
and totals before and after local filtering. The page has no update timestamp
or pagination. `results` contains the sessions. Report the listings as published,
with completeness and seat availability unknown. No prices or bookings.

Errors include 2 for invalid input or no match on a populated day, 3 for
missing system zone data, 4 for blocking or throttling, 5 for network failure
and 6 for a stale, incomplete or unexplained empty schedule.

[Wallis terms of use](https://wallis.com.au/terms-of-use/) describe the site
as general information, disclaim accuracy and completeness, and reserve the right
to change session times and dates without notice. No open licence is stated.
See [source notes](references/source-notes.md) for parsing and access details.
