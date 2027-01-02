---
name: au-ambulance-response
description: "Read Australian annual Code 1 ambulance response times for each state or territory and its capital city. Median and 90th percentile minutes with reporting limits. Historical data only. No live wait estimates or local districts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Productivity Commission"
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
  thecolab.source_url: "https://www.pc.gov.au/ongoing/report-on-government-services/health/ambulance-services/"
  thecolab.allowed_domains: "www.pc.gov.au, assets.pc.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ambulance response by state and capital city

Use [Report on Government Services, Ambulance services](https://www.pc.gov.au/ongoing/report-on-government-services/health/ambulance-services/),
Table 11A.5. Select a state or territory name or abbreviation and optionally
a July–June financial year in the latest ten-year series.

```bash
python3 skills/au-ambulance-response/scripts/cli.py NT
python3 skills/au-ambulance-response/scripts/cli.py NSW --json
python3 skills/au-ambulance-response/scripts/cli.py SA --year 2019-20 --json
python3 skills/au-ambulance-response/scripts/cli.py "Western Australia" --year 2023–24
```

- Report minutes within which 50% (median) or 90% of first responding
  ambulance resources reached the scene of Code 1 incidents. Preserve
  the area. Statewide includes the capital city. Capital cities use ABS
  Greater Capital City Statistical Areas. Never predict current arrivals.
- Include relevant notes. Jurisdictions start their clocks at different
  points. NSW 2024-25 covers 1 July 2024 to 4 February 2025 only.
  SA before 2022-23 has a different incident definition. COVID-19
  affected comparisons. Null times retain the source marker. Report
  `skipped_count` and the affected areas and percentiles in `skipped`
  for unreadable times. These rows remain in the output with null minutes.
- Cite the workbook, release date (Sydney calendar), financial year,
  retrieval time in UTC and table. The default is the latest published
  year (`latest_data`). All four percentile and area rows are returned
  together, with no paging.

Credit **Source: based on Productivity Commission data** and identify the
selection and reformatting. The [copyright statement](https://www.pc.gov.au/copyright/)
permits adaptation under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
for Commission material. Exceptions include the Coat of Arms, logo and
third-party content. Obtain any required third-party permission and avoid
implying endorsement. The assets host's robots.txt could not be verified.

See [source notes](references/source-notes.md). JSON uses
`scripts/provenance.py`. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` live.

Productivity Commission robots.txt asks for at least two seconds between requests to www.pc.gov.au. Each lookup reads that host once and downloads the workbook from assets.pc.gov.au.
