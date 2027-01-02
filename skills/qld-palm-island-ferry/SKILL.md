---
name: qld-palm-island-ferry
description: "Queensland, Australia SeaLink ferry departures between Townsville and Palm Island by published month and day. Includes extra departures, timing and freight markers and explicit no-service notices. No live confirmation, booking or fares."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "SeaLink North Queensland"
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
  thecolab.source_url: "https://www.sealink.com.au/palm-island/ferry-information/timetable/"
  thecolab.allowed_domains: "www.sealink.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Palm Island ferry timetable

Read the monthly HTML tables on [SeaLink’s Palm Island route page](https://www.sealink.com.au/palm-island/ferry-information/timetable/).

```bash
python3 skills/qld-palm-island-ferry/scripts/cli.py --day "December 24"
python3 skills/qld-palm-island-ferry/scripts/cli.py --day "December 25" --json
python3 skills/qld-palm-island-ferry/scripts/cli.py --json
```

- Omit `--day` for all published HTML rows or match the printed month
  and day without asterisks. Examples depend on which dates are listed.
  Keep duplicate dates with distinct departures. Both columns give
  departures in AEST (UTC+10). Neither is an arrival.
- Keep the printed date markers, timing and freight notes, and explicit
  no-service rows. Unlisted dates are unknown. HTML and PDF coverage
  can differ. The HTML has no year. Include the source URL, UTC retrieval
  time and page revision with its printed offset (`latest_data`).
- **25 and 29 January conflicts** at verification. On 25 January the
  page gave noon and 2.15pm from Townsville and Palm Island respectively.
  The PDF gave 7.30am and 9.30am. On 29 January the page gave 3.15pm from
  Palm Island and the [January 2027 PDF](https://cms-cdn.travellink.com.au/volumes/sealink/images/January_2026-12-10-225918_gdzs.pdf?v=1796943558)
  gave 2.15pm. Surface the warning. Actual operation is unknown.
- JSON gives returned and total row counts for one unpaged document.
  Invalid or unlisted day exits 2, access or rate limit 4, network
  failure 5, changed or incomplete page 6.

[SeaLink’s conditions](https://www.sealink.com.au/palm-island/terms-and-conditions/)
state that schedules may change without notice. Copyright © 2026 Kelsian
Group Limited. No open licence or commercial reuse grant found.
See [source notes](references/source-notes.md).
