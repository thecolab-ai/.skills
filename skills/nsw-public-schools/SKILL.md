---
name: nsw-public-schools
description: "Find NSW government schools in Australia by school name, suburb or postcode. Get school code, address, phone, website, level of schooling, selective status and opportunity class flag. Excludes non-government schools, catchments, enrolment eligibility and rankings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "education"
  thecolab.source_owner: "NSW Department of Education"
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
  thecolab.source_url: "https://data.nsw.gov.au/data/dataset/nsw-education-nsw-public-schools-master-dataset"
  thecolab.allowed_domains: "data.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW public school directory

From the skill folder, supply one search field.

```bash
python3 scripts/cli.py --postcode 2000 --json
python3 scripts/cli.py --name "Newcastle High School"
python3 scripts/cli.py --suburb "Millers Point"
```

Name matches a case-insensitive substring of at least three characters.
Town or suburb matches the entire field without regard to case. A postcode
matches the school's physical address. All matching rows are returned.
An unknown name or location gives an error.

Keep `Level_of_schooling` with each record. The directory includes specialist
schools and education centres. Preserve the published `Selective_school`
label and `Opportunity_class` flag (Y or N). These say nothing about vacancies.
A location match cannot establish catchment or eligibility. Use the
[School Finder](https://education.nsw.gov.au/school-finder) for boundaries.

Quote the NSW Department of Education and `meta.latest_data`, the extraction
date in the directory. The CLI uses the Sydney calendar (AEST/AEDT) for its
age check. Retrieval time is UTC. Phone numbers are as published, often
without area codes. See [source notes](references/source-notes.md).

The [dataset notes](https://data.nsw.gov.au/data/dataset/nsw-education-nsw-public-schools-master-dataset)
license departmental data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI and fixture select directory columns only. ACARA's separately
restricted ICSEA data is excluded.
