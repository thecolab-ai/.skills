---
name: auckland-bfm-shows
description: "Look up the weekly 95bFM radio schedule in Auckland, New Zealand by weekday or show title. Returns listed start and end times and programme links. Excludes live playback, playlists and date-specific changes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "95bFM"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://95bfm.com/shows"
  thecolab.allowed_domains: "95bfm.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland 95bFM weekly radio schedule

Run from the skill folder. Each lookup reads the [95bFM shows page](https://95bfm.com/shows).

```bash
python3 scripts/cli.py --day Sunday
python3 scripts/cli.py --search Graveyard --json
python3 scripts/cli.py --day Friday --search Drive
```

Omit both filters to list the week. Use a full weekday name and a title
fragment, both case insensitive. The weekday is when the show **starts**.
A Sunday 11pm show ending at 1am runs into Monday. Times are Auckland
local wall times (Pacific/Auckland, NZST or NZDT as applicable).

Quote the day, time, title, programme link, source and UTC retrieval time.
This recurring timetable has no effective date. It cannot establish what
is playing now, holiday substitutions, cancellations or episode dates.

- Each start has one or more `listings`. When `conflict` is true, report
  both the grid and list versions. Do not select one as correct. A title
  search can match either version. `ends_next_day` applies to that version.
- `meta.total` counts distinct readable weekday starts across the week.
  `returned` and `conflicts` refer to filtered slots. If `partial` is true,
  mention skipped entries and slots present in only one view. No match in
  a partial week leaves other matches unknown. If entries were skipped,
  a search with no verified match exits 6.
- [95bFM robots.txt](https://95bfm.com/robots.txt) specifies
  `search=yes,ai-train=no,use=reference` and disallows some crawlers.
  Use for reference, credit 95bFM and link to the page. No open licence
  for reuse was found. Check permission before redistribution.

See [source notes](references/source-notes.md) for parsing and error handling.

Allow at least 10 seconds between 95bFM requests per robots.txt, which excludes /search/ and named crawlers including GPTBot and permits reference use but no AI training.
