---
name: nt-crocodile-captures
description: "Count recorded crocodile captures in Australia's Northern Territory by year or month, region, zone and species. Returns first and last recorded dates from the daily workbook. Excludes sightings, trap coordinates, abundance and safety assessments."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Parks and Wildlife Commission of the Northern Territory"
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
  thecolab.source_url: "https://data.nt.gov.au/dataset/nt-crocodile-capture-zones-and-daily-count"
  thecolab.allowed_domains: "data.nt.gov.au,ftp-dlrm.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory crocodile captures

Run from this directory using Python 3.10+ and network access.

```bash
python3 scripts/cli.py --period 2026 --region Darwin
python3 scripts/cli.py --period 2026-12 --zone 'Upper Harbour' --json
python3 scripts/cli.py --period 2025 --species freshwater --json
```

Choose a calendar year or month in NT local time (ACST, UTC+09:30 year-round). Optional region and zone filters match complete labels ignoring case. One zone can appear in more than one region. Use saltwater or freshwater for one species. Without filters all recorded groups in the period are returned together.

Report the capture count and first and last recorded dates for each region, zone and species. Use `capture_methods` for counts by published method within the selection and each group. These records include the method Destroyed. Only the Trap count answers a question about trapping. Unreported denotes a blank or absent method. Unreadable denotes a damaged method on an otherwise verified capture. These captures remain in totals. Report workbook rows in `meta.unreadable_method_rows` separately from skipped captures. Include total captures, group count, source URL, latest capture date in the workbook, export date and UTC retrieval time. The export can lag events and ongoing periods can change. Coverage of earlier years is uncertain. An absent group or date does not establish zero. For an empty `results` array, report no matching daily records. The capture count is unknown (`total_captures` is null).

When partial, mention skipped sheet rows and counts of unknown zones. Records without a zone remain in unfiltered zone totals under null. A zone filter excludes these records. The unknown count is after period, region and species filtering and before zone filtering.

Use the [NT daily records](https://data.nt.gov.au/dataset/nt-crocodile-capture-zones-and-daily-count) only for recorded captures. They cannot establish animal presence, absence, population or safety. No exact capture locations are provided.

Supplied by the Department of Environment, Parks and Water Security. Copyright Northern Territory Government. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Records are filtered and grouped. The fixture trims fields and resequences IDs. See [source notes](references/source-notes.md).

The data.nt.gov.au robots.txt excludes /api/ and asks for ten seconds between requests to the portal.
