---
name: auckland-northland-clm-prices
description: "Check CLM pool admission prices in Auckland and Northland, New Zealand. Look up casual adult, child and spectator rates, Swim Plus, multi-visit passes, extras and concession notes at nine centres. Excludes ongoing memberships, opening hours and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,northland"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Community Leisure Management (CLM)"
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
  thecolab.source_url: "https://www.clmnz.co.nz/facility-management/"
  thecolab.allowed_domains: "www.clmnz.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# CLM pool price tables

Read a centre’s published casual and pass tables. Run from this directory.

```sh
python3 scripts/cli.py whangarei --json
python3 scripts/cli.py cameron --item "Adult Swim"
python3 scripts/cli.py point-erin --item "Supervising Adult" --json
python3 scripts/cli.py kauri-coast --item "Kauri Passes"
```

Choose `whangarei`, `kauri-coast`, `parnell`, `point-erin`, `cameron`,
`mount-albert`, `otahuhu`, `massey-park` or `franklin`. Centre names
accept macrons and ignore case. Full centre names and the abbreviations
`Pt Erin` and `Mt Albert` also work. Optionally match
part of a section, row or column label ignoring case. Return the complete
matching rows. Both Community Service Card and Community Services Card
match the same text. Unknown centres and no verified match are errors.

- Report the centre, section, item, column labels and listed NZD amounts
  together with any fee-change notices, page notes, group conditions and warnings. Keep per-hour,
  family and facility qualifications. Dashes do not establish free entry.
  A null column means unlabelled. Do not assign a rate category to it.
- Cameron's Casual Visits and Visit Passes tables can differ. Present both
  with their labels and confirm with CLM before relying on either rate.
- Cite the centre price URL and UTC retrieval time. CLM gives no effective
  date for these tables. Local time uses Pacific/Auckland. `total` counts
  data rows across the single page, `returned` counts matches. Report
  `partial` with `skipped` rows, tables or notes. No ongoing memberships,
  availability, opening hours, concession decisions or bookings.

[CLM's facility directory](https://www.clmnz.co.nz/facility-management/)
and centre pages credit © CLM. No general reuse terms or open licence found.
Attribute CLM and check permission before redistribution or commercial use.
MIT covers the code. See [source notes](references/source-notes.md).
