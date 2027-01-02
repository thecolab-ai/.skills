---
name: au-ndis-sda-dwellings
description: "Look up Australia's NDIS Specialist Disability Accommodation dwelling counts by state, SA3, SA4, design category and building type. Latest enrolled or pipeline snapshot only. No vacancies, rents or occupancy."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "National Disability Insurance Agency"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://dataresearch.ndis.gov.au/reports-and-analyses/specialist-disability-accommodation-sda-data"
  thecolab.allowed_domains: "dataresearch.ndis.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Specialist Disability Accommodation dwellings

Read the latest [NDIA SDA dwelling tables](https://dataresearch.ndis.gov.au/reports-and-analyses/specialist-disability-accommodation-sda-data).
Run from this skill directory.

```bash
python3 scripts/cli.py enrolled --state ACT --sa3 Belconnen
python3 scripts/cli.py pipeline --state VIC --sa3 Geelong --design Robust --json
python3 scripts/cli.py enrolled --state NSW --sa3 Wyong --building "Group home, 5 resident" --json
```

Choose enrolled or pipeline. Combine exact case-insensitive filters for
state, SA4, SA3, design and building. Use state with area names.
Statistical areas use 2016 boundaries. Omitted filters include all values.
Building labels can differ between files. Results sum dwelling counts by
state, design and building over the selected areas in one quarter.

- Report the quarter end, measure, filters, source URL, UTC retrieval,
  snapshot rows, matched rows, groups and dwelling count. If partial,
  report skips and describe dwelling counts as covering only verified rows.
  Skipped rows with unreadable dates are outside the snapshot row total.
- Counts give dwellings. Building labels can disagree with the separate
  maximum-resident field. Never infer places, residents, capacity,
  advertised vacancies or availability.
- Pipeline figures come from providers. They may omit construction,
  temporarily include enrolled dwellings or change before enrolment.
  Since 30 March 2026 the agency removes entries that have gone 36 months
  without enrolment. Never add pipeline and enrolled totals.

© National Disability Insurance Scheme Agency 2013. Grouped extracts under
[NDIA copyright terms](https://dataresearch.ndis.gov.au/copyright), CC BY 4.0
except logos, trade marks, third-party and otherwise specified material.
Credit NDIA and identify changes. Commercial linking requires written
permission. See the [data disclaimer](https://dataresearch.ndis.gov.au/public-data-sharing/data-disclaimer)
and [source notes](references/source-notes.md).
