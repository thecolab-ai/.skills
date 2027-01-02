---
name: au-aged-care-homes
description: "Find Australian residential aged care homes and operational beds by suburb, postcode, local government area, home or registered provider in the 30 June 2026 national stocktake. Historical Residential Care records only. No vacancies, present availability, star ratings or home care branches."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Department of Health, Disability and Ageing via AIHW GEN"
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
  thecolab.source_url: "https://www.gen-agedcaredata.gov.au/resources/access-data/2026/october/list-of-aged-care-homes-and-branches-30-june-2026"
  thecolab.allowed_domains: "www.gen-agedcaredata.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian residential aged care homes

Look up government-subsidised Residential Care records from the national
**30 June 2026** stocktake. Run in this directory with Python 3.10+.

```sh
python3 scripts/cli.py --postcode 0810
python3 scripts/cli.py --suburb Marsfield --state NSW --json
python3 scripts/cli.py --provider "DPG Services" --lga "Greater Geelong" --json
```

Search by exact physical suburb, four-digit postcode or exact 2023 local
government area name (`--lga`). Use `--name` for part of a home name or
`--provider` for part of the registered provider name. Text matching
ignores case, accents and quotes and treats dashes as spaces. Combine filters, optionally including
the state or territory abbreviation. Keep leading zeros. Each lookup reads
the national file. Results follow sheet order. `--limit` defaults to 20
and accepts 1–200. Report returned and matched counts. A true `meta.partial`
means the limit omitted matches, some rows were unverifiable, or the
area and organisation columns were absent. Report
`skipped_count` and the names and AUS row numbers in `skipped`. Counts of
matches cover verified rows only.

Give the home, registered provider, listed physical address, operational bed
count and snapshot date together. The workbook also gives the provider's
`organisation_type` and the home's `lga`. This annual snapshot cannot establish
vacancies, current capacity, ratings or continued operation. Each row is
a program payment record. Different records can have the same name or
address and a record can cover more than one site. Preserve source rows.
Excludes service delivery branches, transition care, multi-purpose services
and flexible care programs. No match leaves present services unknown.

Source — Department of Health, Disability and Ageing,
[List of aged care homes and branches, 30 June 2026](https://www.gen-agedcaredata.gov.au/resources/access-data/2026/october/list-of-aged-care-homes-and-branches-30-june-2026),
published on AIHW GEN. Retrieval times are UTC. Data dates are Australian
calendar dates. Filtered extract, © Australian Institute of Health and Welfare.
[GEN copyright](https://www.gen-agedcaredata.gov.au/copyright) provides
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exclusions for
logos, Commonwealth Coat of Arms, trademarks, third-party and separately
licensed material. Credit AIHW and identify changes. See
[source notes](references/source-notes.md).
