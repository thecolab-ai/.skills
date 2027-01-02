---
name: vic-state-election
description: "Look up Victoria's 2026 state election results in Australia by Legislative Assembly district. Returns the declared elected member, enrolment, formal and informal ballots, candidate first preferences and votes after distribution. Excludes upper house, federal and statistical two-party-preferred results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "government"
  thecolab.source_owner: "Victorian Electoral Commission"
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
  thecolab.source_url: "https://vec.vic.gov.au/results/2026-results/district-election-page"
  thecolab.allowed_domains: "vec.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria state election results

Look up one Legislative Assembly district in the 2026 Victorian state election.
Use the exact name, ignoring case and an optional trailing `District`.

```sh
python3 skills/vic-state-election/scripts/cli.py Richmond --json
python3 skills/vic-state-election/scripts/cli.py Hawthorn
python3 skills/vic-state-election/scripts/cli.py Mildura --json
```

Report the VEC's elected member, enrolled voters, formal, informal and total
ballots. Each candidate table shows votes and the published percentage of
formal ballots. A null party means the cell was blank. Use `after_distribution`
for the two finalists. The separate statistical Labor versus Coalition table
can have different candidates and is excluded.

This is a fixed election. It cannot establish current representation, later
by-election results or upper house seats. `latest_data` is the [district
index](https://vec.vic.gov.au/results/2026-results/district-election-page)
update, assumed Australia/Melbourne with daylight saving. Retrieval is UTC.
There is no paging. The lookup checks all 88 declarations and reads one
district page. Treat any error as an unknown result. Exit 2 means invalid
input, 4 blocked or limited, 5 unavailable and 6 changed or inconsistent data.

© Victorian Electoral Commission. [VEC terms](https://vec.vic.gov.au/legal)
apply CC BY 4.0 unless otherwise stated, excluding images, photographs,
videos, branding including the VEC logo and third-party material. Attribute
the VEC and link to the district page. See [source notes](references/source-notes.md).
