---
name: au-cricos
description: "Look up an Australian CRICOS course code for overseas students in the monthly register export. Returns institution, provider code, course, duration, estimated fees, expiry flag and listed locations. Excludes real-time registration, enrolment and visa eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Australian Government Department of Education"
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
  thecolab.source_url: "https://data.gov.au/data/dataset/cricos"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# CRICOS course lookup

From the skill folder, supply the seven-character **course** code. Preserve
leading zeros. The final character can be a digit or a letter.

```bash
python3 scripts/cli.py 001961J --json
python3 scripts/cli.py 0100139
```

- Quote the institution, provider code, course name, course code, `Expired`
  flag and snapshot date together. An absent code is unknown.
- The [Department of Education export](https://data.gov.au/data/dataset/cricos)
  is monthly. The department directs users to the [live register](https://cricos.education.gov.au/)
  for current information. No inference about admission, visa eligibility,
  places available or current fees follows from this export.
- Fees and estimated total cost are published AUD course amounts. Preserve
  them as shown, including zeros. Duration is in weeks. Never infer a yearly
  price or fill missing fees from the total.
- `location_rows` counts matching published rows, including any repeats.
  Null means unknown. A missing location list cannot establish where
  teaching occurs. Keep each location's own label, city and state.
- `latest_data` is the snapshot date. The age check uses Australia/Sydney
  (AEST or AEDT), and `retrieved_at` is UTC.

Credit the Australian Government Department of Education, Commonwealth
Register of Institutions and Courses for Overseas Students (CRICOS),
[CC BY 2.5 Australia](https://creativecommons.org/licenses/by/2.5/au/).
The CLI filters and combines two CSVs. See [source notes](references/source-notes.md).
