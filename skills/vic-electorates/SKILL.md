---
name: vic-electorates
description: "Look up Victoria, Australia state electoral districts, regions, local councils and wards by locality or postcode. Returns every matching VEC row with published enrolment and property counts. No address-level or personal roll lookup."
license: MIT
compatibility: "Requires Python 3.10+, system time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "government"
  thecolab.source_owner: "Victorian Electoral Commission"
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
  thecolab.source_url: "https://www.vec.vic.gov.au/enrolment/electoral-roll-statistics"
  thecolab.allowed_domains: "www.vec.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victorian electorates by locality and postcode

Read the quarterly Victorian electorates spreadsheet from
[VEC electoral roll statistics](https://www.vec.vic.gov.au/enrolment/electoral-roll-statistics).
Supply one exact locality (case insensitive) or a four-digit postcode.

```bash
python3 skills/vic-electorates/scripts/cli.py Abbotsford
python3 skills/vic-electorates/scripts/cli.py 3004 --json
python3 skills/vic-electorates/scripts/cli.py Melbourne --json
```

Return all matching rows. Keep district and region with each council and
ward. Keep “Unsubdivided” as published. LGA is the workbook's code and
can differ by ward within a municipality. A locality may span postcodes,
wards, councils or state districts. Never pick one for a person's address
or infer enrolment from these data.

Counts are properties (households) and electors for **state enrolled
electors only** in the given row. Use the workbook date, source and file
links and UTC retrieval time. Totals count workbook rows. Name skipped
rows when partial. Over 120 days old, quote only as historical. A miss
cannot establish that a locality has no electors.

© Victorian Electoral Commission. [VEC legal notice](https://www.vec.vic.gov.au/legal)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except
for images, photographs, videos, branding and third-party material. Keep
that credit and identify changes. Extracts select rows and reformat fields.
See [source notes](references/source-notes.md).
