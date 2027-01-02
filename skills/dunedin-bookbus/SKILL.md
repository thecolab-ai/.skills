---
name: dunedin-bookbus
description: "Find Dunedin, New Zealand Bookbus mobile library stop locations and weekly times by suburb or weekday. Includes the linked Bookbus holiday service break and stop-specific exceptions. No live vehicle tracking or branch hours."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Dunedin Public Libraries, Dunedin City Council"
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
  thecolab.source_url: "https://www.dunedinlibraries.govt.nz/locationhours/bookbus"
  thecolab.allowed_domains: "www.dunedinlibraries.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin Bookbus

Use the [mobile library timetable](https://www.dunedinlibraries.govt.nz/locationhours/bookbus).
Always check `meta.service_break` before reporting a weekly time. The
Bookbus can stop running well before the branches close and return later.

```bash
python3 skills/dunedin-bookbus/scripts/cli.py --json
python3 skills/dunedin-bookbus/scripts/cli.py --suburb Portobello --json
python3 skills/dunedin-bookbus/scripts/cli.py --day Tuesday --json
```

- Use a full weekday Monday to Saturday, an exact suburb ignoring case and
  macrons, or both. Omit filters for the entire table. `total` and `returned`
  count weekly stop times before and after filtering. Suburbs may have
  multiple stops. Preserve each location and any school holiday condition.
- When `break_in_effect` is true, lead with the interruption and published
  resumption date. This compares the current local date with the last and
  return dates, excluding both endpoints. A null notice or past break
  leaves other interruptions unknown. No next visit or live service claim.
- Cite the timetable link, its last modified date (`latest_data`), UTC
  retrieval time and any service notice with its own link and article date.
  Times and calendar dates are local to Dunedin (Pacific/Auckland).
- Exit 2 means invalid input or no match. Exit 4 means blocked or rate
  limited, 5 network failure and 6 changed timetable or unverified notice.

© Dunedin City Council, all rights reserved. The [terms](https://www.dunedinlibraries.govt.nz/terms-and-conditions)
disclaim accuracy and ask visitors to exercise their own judgement. No open
reuse licence was identified. Check permission for redistribution.
See [source notes](references/source-notes.md).
