---
name: vic-vaccination-coverage
description: "Look up Victoria, Australia’s published rolling annual childhood vaccination percentages by age cohort and vaccine for research. Includes whole population and Aboriginal and Torres Strait Islander figures. Historical periods only. No individual records, schedule advice or local-area estimates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "health"
  thecolab.source_owner: "Victorian Department of Health"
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
  thecolab.source_url: "https://www.health.vic.gov.au/immunisation/vaccination-coverage-rates-for-victoria"
  thecolab.allowed_domains: "www.health.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Childhood vaccination coverage in Victoria

Use for research within the limits below. Run from this skill directory
with Python 3.10+ and Australia/Melbourne time zone data. Leave at least
10 seconds between requests in line with the site's crawl delay.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --age 2 --vaccine MMR --json
```

The default is the published Fully immunised row for each age cohort.
Choose an age in years (1, 2 or 5) or one table label. DTP, Polio and
Fully are listed at all three ages. Hep B, HIB and Pneumo are listed at
1 and 2. MenC, MMR and Varicella are listed only at 2. Omit age to see
all listed cohorts for a measure.

Report the rolling annual percentages **with all four assessment quarters**,
the exact age range in months and population headings. The whole population
includes Aboriginal and Torres Strait Islander children. The tables give no
denominators. Never infer counts or compare the two columns as separate groups.

These are historical figures. Present coverage is unknown. The last
assessment quarter in `meta.latest_data` is distinct from the UTC retrieval
time. Dates follow Victorian calendar quarters. Excludes the separate
multi-year chart, local coverage, individual records and clinical advice.

[Victorian Department of Health](https://www.health.vic.gov.au/immunisation/vaccination-coverage-rates-for-victoria),
from the Australian Immunisation Register. © State of Victoria.
The [copyright terms](https://www.health.vic.gov.au/copyright) allow limited
copies under the Copyright Act 1968 (Cth), including for research and study.
They otherwise prohibit reproduction, publication, adaptation, communication
and other use, particularly commercial use. MIT covers the code only.
See [source notes](references/source-notes.md).
