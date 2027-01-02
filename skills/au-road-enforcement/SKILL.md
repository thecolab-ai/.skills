---
name: au-road-enforcement
description: "Look up annual Australian roadside breath and drug test counts and reported positives by state or territory. Includes missing records and proxy warnings. No individual results, fines or live policing locations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "National Road Safety Data Hub"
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
  thecolab.source_url: "https://datahub.roadsafety.gov.au/driver-behaviour/police-enforcement"
  thecolab.allowed_domains: "datahub.roadsafety.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian roadside tests

Read the [police enforcement release](https://datahub.roadsafety.gov.au/driver-behaviour/police-enforcement).
Use the latest reporting year by default, or select a published year and
state or territory name or abbreviation.

```bash
python3 skills/au-road-enforcement/scripts/cli.py
python3 skills/au-road-enforcement/scripts/cli.py --state NT --year 2025 --json
python3 skills/au-road-enforcement/scripts/cli.py --state VIC --year 2018
python3 skills/au-road-enforcement/scripts/cli.py --state "New South Wales" --year 2008
```

- Report the year, jurisdiction and separate counts for breath and
  roadside drug tests conducted and positives reported. The year refers
  to the offence or legal action. Counts can be revised.
- Keep the warning. Police may use charges or fines as proxies for
  positive results. Drug testing may be targeted. The series can cover
  different populations, so do not divide one by another.
- A missing count is unknown, even when the corresponding positive count
  is available. Preserve `unknown` fields and `meta.partial`. All files
  are downloaded in full. Report any `skipped_count` and `skipped` entries.
  Without a state filter, `meta.national` includes the Hub's published
  breath and drug test totals for the year. `returned` counts selected jurisdictions out of
  `total` for one year.
- Cite the National Road Safety Data Hub, release date, workbook links
  and UTC retrieval time. `meta.latest_data` is the release's final
  reporting year. Dates have no time of day. Staleness uses Sydney time.

Credit © Commonwealth of Australia. The [data catalogue](https://catalogue.data.infrastructure.gov.au/dataset/road-safety-enforcement-data)
specifies no licence. The [department's copyright terms](https://www.infrastructure.gov.au/copyright)
apply CC BY 4.0 where marked. Do not assume commercial reuse rights.
See [source notes](references/source-notes.md) for coverage and terms.
JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline
and `scripts/smoke_test.py` live.
