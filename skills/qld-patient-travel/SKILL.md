---
name: qld-patient-travel
description: "Look up Queensland, Australia Patient Travel Subsidy Scheme (PTSS) rates for private vehicles, commercial travel, paid accommodation and stays with friends or family. Includes distance basis and exclusions. No eligibility decisions, personal claims or calculations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "health"
  thecolab.source_owner: "Queensland Government"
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
  thecolab.source_url: "https://www.qld.gov.au/health/services/travel/subsidies/ptss-subsidies"
  thecolab.allowed_domains: "www.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland patient travel subsidies

Read the Queensland Government’s [PTSS subsidy tables](https://www.qld.gov.au/health/services/travel/subsidies/ptss-subsidies)
with Python 3.10+ and internet access from this skill directory.

```bash
python3 scripts/cli.py travel
python3 scripts/cli.py accommodation --json
python3 scripts/cli.py --json
```

Omit the section for both tables. Quote the published rate in AUD and
`meta.conditions` for the relevant section.

- For travel, include the approved mode, fare or mileage basis, distance
  endpoints, terminal wording, shared car exclusion and facility booking terms.
  The terminal rules use strict inequalities. Leave the exact boundary open.
- For accommodation, keep “up to” with the commercial nightly rate.
  Include the private stay definition, inpatient and escort distinction,
  GST wording and what happens when the facility pays.

Report the source, page update in Queensland local time (AEST), retrieval
time (UTC), scope and warning. The page gives general subsidy information.
Do not infer eligibility, calculate payments, request patient details or
submit claims.

JSON includes `results` and `meta`. Totals cover the selected tables. If
`partial`, name the skipped rows and avoid quoting their amounts. Exit 2
means an invalid section or flag, 4 blocked or rate limited, 5 fetch failure,
6 unverifiable data. See [source notes](references/source-notes.md).

© The State of Queensland 2026. [Copyright terms](https://www.qld.gov.au/legal/copyright)
specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise
stated. Keep the notice and attribute the State of Queensland. Exclusions
include government logos, trademarks and third-party material. Tables and
conditions are selected, regrouped and normalised for whitespace.
