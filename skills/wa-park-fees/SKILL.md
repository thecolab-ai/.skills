---
name: wa-park-fees
description: "Look up Western Australian park entry and camping fees for recreational visits, including the list of parks with entry fees, special pass exceptions, concessions and Mitchell Falls family rates. Private non-commercial use only. No bookings, fee calculations or pass sales."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "WA Department of Biodiversity, Conservation and Attractions"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://exploreparks.dbca.wa.gov.au/fees"
  thecolab.allowed_domains: "exploreparks.dbca.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA recreational park fees

Use [Explore Parks WA](https://exploreparks.dbca.wa.gov.au/fees) for private,
non-commercial lookups. Each command reads one full schedule.

```bash
python3 skills/wa-park-fees/scripts/cli.py entry --json
python3 skills/wa-park-fees/scripts/cli.py camping
```

- `entry` returns the standard vehicle, large vehicle and motorcycle rows.
  Keep per-person and per-vehicle amounts separate. Always include relevant
  `meta.conditions` and `meta.exceptions`, including separate visitor passes.
  `meta.parks_listed` contains the site's park table by region. A park may
  appear only in the exceptions. Absence does not establish free entry.
- `camping` returns campground categories with the age bands in
  `meta.columns`. Keep the separate Mitchell Falls adult and family
  rates with their own units. Include child and first-day entry conditions.
  No facility classification for an individual campsite is inferred.
- Fees are AUD. Report N/A as published. No pass price comparisons,
  calculations, concession decisions, campsite availability or bookings.
- Both accept `--json`. `meta.total` counts rate categories on one page.
  `latest_data` is the page update date in WA, with retrieval time in UTC.
  Report that date as the effective period is unknown.
- Exit 2 means invalid schedule or flag, 4 blocked access, 5 network failure
  and 6 changed or incomplete tables.

© Government of Western Australia. [Copyright](https://exploreparks.dbca.wa.gov.au/copyright)
permits unaltered reproduction for private, non-commercial use with the
site acknowledged. Publication, broadcast or communication to the public
requires consent. See [terms](https://exploreparks.dbca.wa.gov.au/terms-conditions)
and [source notes](references/source-notes.md).

`scripts/test_contract.py` runs offline with synthetic prices and parks.
`scripts/smoke_test.py` adds a live read.
