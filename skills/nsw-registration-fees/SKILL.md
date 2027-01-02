---
name: nsw-registration-fees
description: "New South Wales, Australia rego fees, vehicle tax tables by tare weight, transfers, pink slip and blue slip inspection prices. Includes published discount notices. No personalised total, weight assignment or eligibility check."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "State of New South Wales"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nsw.gov.au/driving-boating-and-transport/driving-nsw/vehicle-registration/fees-concessions-and-forms/vehicle-registration-fees"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW light vehicle registration and inspection fees

Select one table from the skill folder.

```bash
python3 scripts/cli.py motorcycles
python3 scripts/cli.py cars --json
python3 scripts/cli.py pink --json
```

- `cars` covers cars, station wagons and trucks in the printed tare
  bands. Quote the business surcharge wording alongside the figures.
  The first row showing it begins at 3561 kg while the note says over
  3565 kg. `motorcycles` lists the private and business rate.
- `trailers` includes caravans, motorhomes and campervans. `campers`
  is the private caravan and camper trailer table with both rates.
  Both tables overlap at 1500 kg. Leave ambiguous bands unresolved.
- These indicative tax tables include a separate annual registration fee
  in `meta.registration_fee` and the dated discount notice in `meta.notes`.
  Preserve all dates and restrictions. No eligibility decisions, rounding,
  discounts or sums by the CLI. `transfer` is a separate transaction table.
- `pink` and `blue` give inspection maxima including GST. `viiu` gives
  published Vehicle Inspectorate charges and reinspection conditions.
  See [inspection fees](https://www.nsw.gov.au/driving-boating-and-transport/driving-nsw/vehicle-registration/fees-concessions-and-forms/vehicle-safety-check-and-inspection-fees).
- Cite AUD, full notes and warnings, source, NSW page modification date
  (`latest_data`), inspection effective date if applicable and UTC
  retrieval time. Excludes insurance, plates, stamp duty, separate
  concession schedules and heavy vehicle registration charges.

© State of New South Wales. For current information go to www.nsw.gov.au.
[CC BY 4.0 with exceptions](https://www.nsw.gov.au/nsw-government/about-website/copyright)
including third-party material, symbols and logos. The CLI extracts
selected tables and normalises spacing. See `references/source-notes.md`.
