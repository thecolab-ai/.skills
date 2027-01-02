---
name: qld-north-stradbroke-ferry
description: "Queensland ferry departures between Cleveland and Dunwich on North Stradbroke Island (Minjerribah). Read SeaLink vehicle base and passenger water taxi tables including published day restrictions. Excludes real-time changes and availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "SeaLink North Stradbroke Island"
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
  thecolab.source_url: "https://www.sealink.com.au/north-stradbroke-island/ferry-information/timetable/"
  thecolab.allowed_domains: "www.sealink.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cleveland and Dunwich ferry departures

Use [SeaLink North Stradbroke Island](https://www.sealink.com.au/north-stradbroke-island/ferry-information/timetable/)
for the published vehicle and passenger timetables.

```bash
python3 skills/qld-north-stradbroke-ferry/scripts/cli.py vehicle
python3 skills/qld-north-stradbroke-ferry/scripts/cli.py passenger --json
```

- Both ports list departures. Times use Queensland AEST (UTC+10 all
  year) in 24-hour form. JSON keeps the printed cell as well.
- Vehicle times are the base pattern with vessel names. SeaLink may
  add or remove crossings for operational reasons.
- Passenger results keep the Christmas Day timetable separate when
  published. The regular asterisk limits days of operation. The
  Christmas asterisk marks a missing Dunwich bus connection. Preserve
  each restriction. A blank marker cannot confirm a connection.
- Cite the source URL, page revision with its printed offset
  (`meta.page_date` and `meta.latest_data`) and UTC retrieval time.
  The revision does not establish timetable validity or a Christmas
  year. Current operation and availability unknown.
  One unpaged document. Total counts all departures for that ferry type
  across the returned timetables. Avoid combining different timetables.
- Invalid mode exits 2, blocked or limited 4, network failure 5 and
  changed or incomplete schedules 6.

[SeaLink terms and conditions](https://www.sealink.com.au/north-stradbroke-island/terms-and-conditions/)
cover travel. Copyright © 2026 Kelsian Group Limited.
No open licence or commercial reuse grant found.
See [source notes](references/source-notes.md).
