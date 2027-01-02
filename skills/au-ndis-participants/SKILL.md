---
name: au-ndis-participants
description: "Look up Australia's quarterly NDIS participant counts by local government area, LGA service district or SA2. Returns reported privacy bands and the boundary year. Excludes provider numbers, eligibility and personal plans."
license: MIT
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
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://dataresearch.ndis.gov.au/datasets/participant-datasets"
  thecolab.allowed_domains: "dataresearch.ndis.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian NDIS participants by area

Look up active participants by place of residence using the [NDIA participant datasets](https://dataresearch.ndis.gov.au/datasets/participant-datasets). Python 3.10+ with Australian time zones, no login. Run in the skill directory.

## Usage

```sh
python3 scripts/cli.py lga Geelong --state VIC
python3 scripts/cli.py lga --district Barwon --state Victoria
python3 scripts/cli.py sa2 203021039 --quarter 2026-06-30 --json
```

Use an area name fragment or exact nine-digit SA2 code. For LGA queries, `--district` accepts a full service district label, with or without an area fragment. Text comparisons ignore case, accents, quotes and dash variants. Use full state names or codes. Codes are ACT, NSW, NT, QLD, SA, TAS, VIC, WA, OT and MIS. The default quarter is the latest published in that file. Historical coverage varies. Dates are Australian quarter ends, checked against Sydney local date (AEST/AEDT). Retrieval time is UTC.

## Interpretation

LGA rows use 2020 boundaries and include the NDIA service district. SA2 rows use 2016 boundaries. A name can match multiple rows, including multiple districts. Return each separately with geography, state, district or code and quarter. The participants field is text. Preserve `<11` as published. Low counts and related data are modified for privacy. Other can combine missing areas and small numbers. Never infer zero, recover hidden counts or sum rows.

If `meta.skipped_count` is present, report the partial result and name the affected rows in `meta.skipped_records`. No match after skips exits 6.

JSON metadata gives the file and listing links, latest release quarter, selected quarter, total rows in that quarter, matched rows and completion. One full CSV, no pagination. A header-only file is incomplete and exits 6. No match in a populated quarter or invalid input exits 2, blocked access 4, network failure 5, unexpected data 6. Releases older than 185 days carry a warning.

## Rights

© National Disability Insurance Scheme Agency 2013. [NDIA copyright](https://dataresearch.ndis.gov.au/copyright) permits reuse of covered written material under CC BY 4.0 with attribution. Logos, trade marks, third-party and otherwise specified material are excluded. Prior written permission is required for commercial linking, including to sell products or services or increase commercial traffic. NDIA expects use to benefit people with disability. This lookup filters and reformats published data. See [source notes](references/source-notes.md).
