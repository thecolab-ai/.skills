---
name: auckland-east-care-fees
description: "Check Auckland East Care Howick urgent care and ACC fees by age, CSC row and time, including non-resident fees and surcharge notes. Published rates only, no individual bill, eligibility, wait times or clinical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "health"
  thecolab.source_owner: "East Care Accident & Medical Clinic"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://eastcare.co.nz/fees/"
  thecolab.allowed_domains: "eastcare.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# East Care urgent care fees in Howick

Read [East Care's published rates](https://eastcare.co.nz/fees/) for the
Botany Road clinic in Auckland. Run in this skill directory.

```bash
python3 scripts/cli.py --service urgent
python3 scripts/cli.py --service acc --json
```

Omit the service to see both tables. Quote the exact row and time band
(Pacific/Auckland), NZD amount or explicit Free label. Include the notes
on public holidays, late visits, non-residents, payment and extra ACC fees
even when filtering. The Community Services Card (CSC), age and service
rows can overlap. Do not select a rate for a patient, sum charges, extend
the rates past 11 pm or infer that ACC will pay.

Keep the source link, UTC retrieval time and page modification timestamp.
There is no fee effective date. Current charges are unconfirmed. The full
page is checked before filtering. Totals count rows, not individual prices.
Report `meta.partial` for the selection. A blank or unrecognised price is
null (unknown). Quote the affected services, labels and time bands from
`meta.unknown_rates` and the number of affected rows in `meta.incomplete_rows`.
A structural mismatch or no usable prices in the selection gives an error.
Exit 2 indicates invalid arguments, 4 blocked or rate limited, 5 network
failure and 6 changed or incomplete content.

[East Care terms](https://eastcare.co.nz/terms-conditions/) describe CSC
presentation, possible later recognition within seven days and patient
responsibility for uncovered ACC balances. No open licence or commercial
reuse permission identified. Check with the clinic before redistributing.
See [source notes](references/source-notes.md).
