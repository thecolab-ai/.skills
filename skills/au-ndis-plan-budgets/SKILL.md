---
name: au-ndis-plan-budgets
description: "Look up Australian NDIS average annualised plan budgets, active participant count labels and plan utilisation rates by state, district, age, disability and support class. Published group statistics only, no individual funding estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "National Disability Insurance Agency"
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
  thecolab.source_url: "https://dataresearch.ndis.gov.au/datasets/participant-datasets"
  thecolab.allowed_domains: "dataresearch.ndis.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NDIS plan budgets and utilisation

Run from the skill folder. Each lookup reads one quarterly CSV
for one measure from the [NDIA participant datasets](https://dataresearch.ndis.gov.au/datasets/participant-datasets).

```bash
python3 scripts/cli.py budget
python3 scripts/cli.py budget --state NT --district Barkly --age "0 to 8" --support Capital --json
python3 scripts/cli.py utilisation --state NSW --district Sydney --disability Autism --age "9 to 14" --support Core --json
```

The latest release is the default. Add `--quarter 2026-Q2` to select
the report ending June 2026 if still listed. The utilisation period
ends one quarter earlier.
At verification, budgets passed from 2024-Q4 through 2026-Q3 and
utilisation from 2025-Q2 through 2026-Q3. Earlier listed utilisation
downloads fail verification and exit 6. See the [source notes](references/source-notes.md).

Omitted dimensions select the published ALL subtotal. Match labels exactly
ignoring case, accents, quotes and dash styles. Age ranges accept
`9–14` or `"9 to 14"`. Both CapacityBuilding and Capacity Building work. For
utilisation only, --sil-or-sda accepts Yes, No or ALL for plans with
Supported Independent Living or Specialist Disability Accommodation.
Use --disability "(blank)" for an empty utilisation label. This is separate
from Disability_Missing and ALL.

- **Budget** gives average annualised committed support in active plans on
  the reporting date, rounded to the nearest AUD 1,000. Counts may be
  privacy-modified. Keep bounds such as `<58` verbatim. Blank budgets
  are suppressed. A displayed zero may reflect rounding. The rules
  describe withholding through 11 participants, but the CSV publishes
  some averages at exactly 11. Flag this discrepancy when quoting them.
- **Utilisation** gives the percentage used over six months of supports
  ending one quarter before the report date, allowing another quarter for
  payment. Rates for small groups can be absent. Preserve reported zeros.
- Cite reporting date, source URL, UTC retrieval time, source line and
  labels. State and service district refer to residence. Preserve primary
  disability labels even when examples in the linked rules differ.
  Report totals, partial coverage and repeated rows separately. Never add
  groups, infer withheld data or estimate an individual's funding.

© National Disability Insurance Scheme Agency 2013. Selected CSV fields
under [NDIA copyright terms](https://dataresearch.ndis.gov.au/copyright),
CC BY 4.0 except logos, trade marks, third-party and otherwise specified
material. Credit NDIA and identify extracts. Commercial linking requires
prior written permission. See the [data disclaimer](https://dataresearch.ndis.gov.au/public-data-sharing/data-disclaimer)
and [source notes](references/source-notes.md).
