---
name: nsw-charlotte-pass
description: "Australian ski runs and lifts at Charlotte Pass, NSW. Read the resort’s lift hours, run difficulty ratings, grooming and status labels by lift or run with the mountain update date and conflicts. No live opening or safety guarantees."
license: MIT
compatibility: "Requires Python 3.10+ with Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "charlotte-pass"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Charlotte Pass Snow Resort"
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
  thecolab.source_url: "https://charlottepass.com.au/on-mountain/"
  thecolab.allowed_domains: "charlottepass.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Charlotte Pass lifts and runs

Use the [Charlotte Pass mountain page](https://charlottepass.com.au/on-mountain/) to look up which runs appear under a lift, ratings, grooming symbols, published conditions and opening labels.

```sh
python3 scripts/cli.py --run "Easy Starter"
python3 scripts/cli.py --lift Guthries --json
```

Omit both filters to read all lift tabs. Combine case-insensitive name fragments to narrow the results. Keep duplicate run names under separate lifts and retain qualifications such as lower half or hike only. Totals count table rows, which may exceed the number of distinct runs.

**Current operations are unknown.** Always include the source URL, mountain update date, warnings, resort summary and UTC retrieval time with any result. The tabs have no separate timestamps. Treat older reports as historical. Keep extra text next to the lift heading if the labels conflict. Conditional hours are local to NSW (Australia/Sydney, UTC+10 or UTC+11 during daylight saving). They cannot confirm an opening. Keep grooming symbols and N/A as published.

Use `meta.latest_data` for the mountain update day, `meta.warnings` for age and conflicts, and `results` for the selected lifts with matching runs. Unknown names, missing cells and unrecognised tables fail. No weather forecast, safety assessment or ticket availability.

Charlotte Pass holds copyright. The [terms page](https://charlottepass.com.au/terms-conditions/) links to product conditions. No open licence or commercial reuse grant found. Check permission for reuse. MIT covers code only. See [source notes](references/source-notes.md).
