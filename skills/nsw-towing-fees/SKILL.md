---
name: nsw-towing-fees
description: "Check New South Wales maximum tow truck fees for light and heavy vehicles. Look up accident and stolen vehicle towing, mileage, salvage, storage, standby and after-hours charges. No invoice totals or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "NSW Fair Trading"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nsw.gov.au/legal-and-justice/consumer-rights-and-protection/services/your-rights-when-your-vehicle-towed/tow-truck-fees-for-light-vehicles"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW maximum tow fees

Read the NSW Fair Trading [light vehicle](https://www.nsw.gov.au/legal-and-justice/consumer-rights-and-protection/services/your-rights-when-your-vehicle-towed/tow-truck-fees-for-light-vehicles) or [heavy vehicle](https://www.nsw.gov.au/legal-and-justice/consumer-rights-and-protection/services/your-rights-when-your-vehicle-towed/tow-truck-fees-for-heavy-vehicles) summary. Omit the text filter for that entire schedule.

```bash
python3 skills/nsw-towing-fees/scripts/cli.py light --match km
python3 skills/nsw-towing-fees/scripts/cli.py light --match storage --json
python3 skills/nsw-towing-fees/scripts/cli.py heavy --match "Class 4 (B)" --json
python3 skills/nsw-towing-fees/scripts/cli.py heavy --match surcharge
```

- `--match` looks for a case-insensitive substring in a section or item. Check the full label, including exclusions such as “not a motorcycle”. It does not match notes or column names.
- Quote the section, item, charge column and any notes together. Keep first hour, stolen vehicle, later hour, standby and storage charges separate. Preserve percentages, distance thresholds and any explicit zero. Where no time unit is stated, leave it unknown.
- These are summary maximum charges in AUD excluding applicable GST. Include the source conditions and business hours. Do not assign a truck class, calculate a bill or decide whether a charge is lawful.
- Include the source URL, fee period, page revision and UTC retrieval time. Dates and hours are NSW local (Australia/Sydney). Report skipped rows and partial coverage even on no match. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au. [NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions including government marks and third-party material. Tables and notes are extracted and reformatted.
