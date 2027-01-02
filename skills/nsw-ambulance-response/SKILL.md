---
name: nsw-ambulance-response
description: "Check quarterly NSW ambulance totals, incidents per 1,000 people, response counts and times by priority for New South Wales, Australia, or a NSW statistical area. Includes grouped medians, 90th percentiles and suppression notes. Historical statistics only, no live wait times or dispatch."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "health"
  thecolab.source_owner: "Bureau of Health Information"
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
  thecolab.source_url: "https://www.bhi.nsw.gov.au/downloadable-data"
  thecolab.allowed_domains: "www.bhi.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW ambulance activity and response times

Use the [Bureau of Health Information (BHI) quarterly download](https://www.bhi.nsw.gov.au/downloadable-data).
Get the latest published quarter. Each query downloads the ambulance
workbook once (about 7 MB). Use the exact name or ID from `--areas`,
or the numeric SA3 code (e.g. `10901` for `SA3_10901`).
SA3 means Statistical Area Level 3. It can cover multiple suburbs.

```bash
python3 skills/nsw-ambulance-response/scripts/cli.py --areas --json
python3 skills/nsw-ambulance-response/scripts/cli.py --area Albury
python3 skills/nsw-ambulance-response/scripts/cli.py --area "Blacktown - North" --json
```

- For `--area`, read `meta.overall` for published total responses, incidents
  per 1,000 people and the statewide CAT 1 percentage within 10 minutes.
  Keep incidents distinct from responses. Never sum priority counts to fill gaps.
- Report the area, priority, measure and unit. Counts refer to ambulance
  responses. Medians and 90th percentiles are minutes. These historical
  figures cannot predict an individual response time.
- For `grouped: true`, quote the **group of areas** in `additional_notes`
  with the result. A local CAT 1 count and a grouped CAT 1 median have
  different geographic coverage. The CAT 1 90th percentile is statewide
  only. CAT 5–9 has a count only. Never combine quarterly percentiles.
- A null value must retain `note_symbol` and `note_text`. Never infer a
  suppressed count. Include the system change and additional notes that
  apply to the measure. NSW changed response time measurement in July
  2026, so comparisons with previous quarters need caution.
- Use the published quarter and dispatch source date (NSW calendar),
  publication date, workbook URL and UTC retrieval timestamp. Each
  query reads the selected table without paging. `total` and `returned`
  count priority rows for an area. If `partial`, report `skipped_count`
  and `skipped` for unreadable measures across both sheets.

Credit the Bureau of Health Information, Healthcare Quarterly, Ambulance,
reporting period and access date. The workbook Metadata sheet specifies
CC BY 4.0 and requires acknowledgement. Identify the selection and any
changes. The [general website terms](https://www.bhi.nsw.gov.au/copyright)
restrict modification, charging and commercial reuse of site material.
See [source notes](references/source-notes.md) for the dataset terms.

`scripts/provenance.py` formats results. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` live.
