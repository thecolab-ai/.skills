---
name: northland-ngawha-springs
description: "Check Ngāwhā Springs admission prices, Ngā Waiariki sessions and Ngā Puna hours in Northland, New Zealand. Includes general, Northland resident, local and Ngā Uri o Parahirahi rates and proof requirements. No availability, bookings or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "far-north"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Ngā Waiariki Ngawha Springs"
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
  thecolab.source_url: "https://www.ngawha.nz/booking-info.html"
  thecolab.allowed_domains: "www.ngawha.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland Ngawha Springs

Run from this skill folder to read the operator's [booking information](https://www.ngawha.nz/booking-info.html).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --group northland
python3 scripts/cli.py --group local --json
```

Omit the group for all tables. Select `general`, `northland`, `local` or
`uri` (Ngā Uri o Parahirahi) to restrict prices. Full names such as
`--group "Nga Uri o Parahirahi"` and the printed table headings also work.
Report the group heading,
NZD prices and conditions, including any card, family and additional child
wording. Keep Northland and local concessions separate.

- Include the operator's proof requirements with resident prices. Boundary
  maps are on the page. Use the group’s `boundary_map_url` when supplied.
  Never infer eligibility, collect documents or submit
  registration details. A missing price is unknown.
- The Ngā Puna price is a separate row in each table. Weekly hours are
  Pacific/Auckland. The numbered sessions apply only to Ngā Waiariki.
  Actual opening, holiday changes and session availability are unknown.
- When `partial` is true, report `skipped_count` and the entries in `skipped`.
  Unverified concession terms exclude that group. Match `session_numbers`
  to the corresponding `sessions` in order, preserving gaps.
- Include the source URL and UTC retrieval time. The page is undated.
  `total` and `returned` count price groups on one page. No bookings, private
  hire, calculations or health guidance.

The [operator's terms](https://www.ngawha.nz/important-information.html)
cover admission and conduct. No data reuse licence was found. Do not assume
permission for republication or commercial reuse. MIT covers the code.
See [source notes](references/source-notes.md).
