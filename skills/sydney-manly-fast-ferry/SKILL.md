---
name: sydney-manly-fast-ferry
description: "Sydney, Australia Manly Fast Ferry departure times from Manly and Circular Quay Wharf 2. Compare published weekday, weekend and public holiday grids with summer changes. Excludes F1, live status and date-specific confirmation."
license: MIT
compatibility: "Requires Python 3.10+ and network access and Sydney time zone data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "sydney"
  thecolab.category: "transport"
  thecolab.source_owner: "Manly Fast Ferry"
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
  thecolab.source_url: "https://www.myfastferry.com.au/manly-circular-quay/"
  thecolab.allowed_domains: "www.myfastferry.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Manly Fast Ferry

Read the [Manly–Circular Quay route page](https://www.myfastferry.com.au/manly-circular-quay/).
This covers the fast ferry, excluding the separate F1 service.

```bash
python3 skills/sydney-manly-fast-ferry/scripts/cli.py manly weekday
python3 skills/sydney-manly-fast-ferry/scripts/cli.py circular-quay weekend --json
```

- Select the departure wharf, `manly` or `circular-quay`, then `weekday`
  or `weekend`. The latter includes public holidays. Both wharves
  are numbered 2. Times are local to Sydney (AEST or AEDT).
- Report the regular grid and any summer grid **separately**. Give the
  printed period and flag any conflict. For the December 2026 summer
  grid the route page says late January 2027, while the
  [11 December notice](https://www.myfastferry.com.au/2026/12/11/summer-timetable-changes/)
  says Friday 8 January. The precise transition is unknown.
  `past_end_month` only flags a period after the whole end month.
- Cite source and UTC retrieval time. No page revision date shown.
  No live status or confirmation for a particular day. One unpaged
  document. `total` counts matching grids and each `count` counts
  departures. Exit 2 for invalid input, 3 missing time zone, 4 blocked
  or limited, 5 network failure and 6 changed or incomplete grids.

[Manly Fast Ferry terms](https://www.myfastferry.com.au/terms-and-conditions/)
incorporate the Opal terms of use. The operator reserves rights.
No open licence or commercial reuse grant found.
See [source notes](references/source-notes.md).
