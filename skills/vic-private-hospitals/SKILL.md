---
name: vic-private-hospitals
description: "Find phone numbers, street addresses and postcodes in Victoria, Australia for private hospitals or day procedure centres by facility, suburb or postcode. Department of Health contact lists only. Excludes public hospitals, availability and registration checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "health"
  thecolab.source_owner: "Victorian Department of Health"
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
  thecolab.source_url: "https://www.health.vic.gov.au/private-health-service-establishments/private-hospitals"
  thecolab.allowed_domains: "www.health.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria private hospital and day procedure centre contacts

Choose the Department of Health list to search. Some facilities with
“Hospital” in their name appear in the day procedure centre list.
Use both directories separately if the category is uncertain.

```bash
python3 scripts/cli.py hospitals --name "St John of God" --suburb Geelong
python3 scripts/cli.py centres --postcode 3121 --json
```

- Omit filters for the full selected list. Combine a name substring,
  exact suburb (both case insensitive) and four digit postcode.
  Suburb spelling varies in the workbooks. A missing match leaves
  the facility's details unknown.
- Both commands support `--json`. Keep the facility name, Australian
  address and telephone together. Give the workbook link, Excel row,
  workbook modification time (`latest_data`) and UTC retrieval time.
  `total` counts all listed facilities before filters. `returned` counts
  matches. The department gives no per-facility verification dates.
  Current contact details, registration and availability are unknown.
- The [hospital list](https://www.health.vic.gov.au/private-health-service-establishments/private-hospitals)
  and [day procedure centre list](https://www.health.vic.gov.au/private-health-service-establishments/day-procedure-centres)
  update independently. Excludes mobile services and public hospitals.
  Each command waits ten seconds between requests per robots.txt.
  Leave the same interval between runs.

[Copyright](https://www.health.vic.gov.au/copyright) © State of Victoria.
Limited copying under applicable copyright law, including for research
and study. Publication, adaptation and other uses, particularly commercial
use, are restricted. Check permission for the intended use.
See [source notes](references/source-notes.md).
