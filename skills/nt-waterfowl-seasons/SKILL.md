---
name: nt-waterfowl-seasons
description: "Look up Northern Territory, Australia magpie goose and waterfowl season dates by reserve or private land, monthly hours, species and published bag limits. Excludes real-time access, applications and hunting advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.source_url: "https://nt.gov.au/leisure/hunting-and-shooting/magpie-geese-and-waterfowl/magpie-geese-and-waterfowl-season-dates"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT magpie goose and waterfowl seasons

Search the [Northern Territory Government calendar](https://nt.gov.au/leisure/hunting-and-shooting/magpie-geese-and-waterfowl/magpie-geese-and-waterfowl-season-dates)
by part of a reserve name or the private land label. A short name such
as "Shoal Bay Reserve" can omit Coastal, Hunting or Conservation. Use the
full returned name. Omit the label for all areas.

```bash
python3 skills/nt-waterfowl-seasons/scripts/cli.py Howard
python3 skills/nt-waterfowl-seasons/scripts/cli.py "Shoal Bay" --json
python3 skills/nt-waterfowl-seasons/scripts/cli.py private --json
```

- Report each area's opening date and closing timestamp in ACST
  (UTC+9:30 year-round). Check warnings for past dates. Reserve end dates
  vary. Never substitute the general season window for an area date or
  infer the following season.
- Include the source notices, monthly hours and permit conditions from
  `meta`. August hours are for private land only. The private land note
  includes the permission requirement. Keep daily bag wording separate
  from the maximum for extended periods away from home. Preserve species
  names and aliases. If `meta.skipped_count` is present, name the omitted
  areas, months or species in `meta.skipped`. Never fill in missing values.
  No allowance calculations.
- Quote the source date (`latest_data`, page modified, zone unspecified)
  and UTC retrieval time. Check [separate rules](https://nt.gov.au/leisure/hunting-and-shooting/magpie-geese-and-waterfowl/magpie-geese-and-waterfowl-hunting-rules).
  This calendar cannot confirm current access, safety or legal permission.

Credit Northern Territory Government. Its [copyright notice](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restricts reuse to permitted fair dealing for private study, research,
criticism or review, or express Creative Commons terms. No open licence
identified for this page.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for fixtures and a live lookup.
`scripts/provenance.py` formats results.

The NT Government’s robots.txt permits the public pages used here and excludes paths such as `/_media` and `/search`.
