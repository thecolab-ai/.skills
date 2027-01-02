---
name: nsw-social-housing
description: "Look up New South Wales, Australia social housing waiting list household counts by allocation zone and historical median wait in months by DCJ district. Separates priority and general applicants. No individual waiting time forecasts or application status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "NSW Department of Communities and Justice"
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
  thecolab.source_url: "https://dcj.nsw.gov.au/about-us/families-and-communities-statistics/social-housing-waiting-list-data.html"
  thecolab.allowed_domains: "dcj.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW social housing

Use the [DCJ social housing reports](https://dcj.nsw.gov.au/about-us/families-and-communities-statistics/social-housing-waiting-list-data.html) for monthly waiting lists and quarterly historical medians. These reports have different dates and geographic units.

```bash
python3 skills/nsw-social-housing/scripts/cli.py zones --match Newcastle
python3 skills/nsw-social-housing/scripts/cli.py zones --match NN10 --json
python3 skills/nsw-social-housing/scripts/cli.py medians --match "Southern and Western" --json
python3 skills/nsw-social-housing/scripts/cli.py zones --period 2026-10 --match NN7 --json
```

- `zones` gives priority, general and total applicant **households** on the NSW Housing Register at month end by allocation zone. Suspended applications are excluded. Preserve `<5` (suppressed), `NP` (not provided) and blank cells (unknown, JSON null). Never reconstruct missing counts.
- `medians` gives months waited by priority and general applicant households **housed in the preceding 12 months**, by DCJ district. These historical medians cannot predict an applicant's wait or describe those still waiting.
- Default to the latest report. For a dated workbook use `--period YYYY-MM` (quarter-ending month for medians). A missing or unverified period is an error. Historical reports may trigger an age warning.
- Without a filter the complete worksheet results include a separate statewide NSW row. Never add it to regional figures. Search by case-insensitive name fragment or exact zone code. Spaces and dashes in codes are optional. A slash in a zone name can be a space and & can stand for “and”. There is no suburb-to-zone mapping.
- Report the period end (`as_at`, NSW local calendar), units, matched/total row count, report URL, UTC retrieval time, credit and any age warning. JSON has `paging_complete` for the selected workbook. Invalid query or no match exits 2, missing time zone 3, access or network failures 4 or 5, inconsistent or missing report 6.
- See [source notes](references/source-notes.md) for age limits and workbook checks.

When `meta.paging_complete` is false, report `meta.skipped` and
`meta.skipped_records` with the partial answer. Never infer missing values.

© State of New South Wales (Department of Communities and Justice). HOMES/EDW. [Copyright and disclaimer](https://dcj.nsw.gov.au/statements/copyright-and-disclaimer.html). Data and fixture extracts under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Fields selected and reformatted and medians paired by district. Credit the source and date, state modifications and avoid implying endorsement. The licence excludes third-party material, personal information, marks and other exceptions listed by DCJ.

DCJ robots.txt permits the report pages and workbook downloads.
