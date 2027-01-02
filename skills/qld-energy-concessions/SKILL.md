---
name: qld-energy-concessions
description: "Look up daily electricity and reticulated natural gas rebates for residential home parks and multi-unit premises in Queensland, Australia, or the Home Energy Emergency Assistance cap and conditions. Excludes annual household rates, eligibility decisions and payment estimates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "energy-water-and-telecoms"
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
  thecolab.source_url: "https://www.qld.gov.au/community/cost-of-living-support/concessions/energy-concessions"
  thecolab.allowed_domains: "www.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland energy concessions

Read the [Queensland Government energy concessions pages](https://www.qld.gov.au/community/cost-of-living-support/concessions/energy-concessions).
Run from this directory with Python 3.10+ and internet access. No key required.

```bash
python3 scripts/cli.py daily --json
python3 scripts/cli.py emergency --json
```

- Use `daily` for residential home parks and multi-unit premises. Preserve
  both GST treatments, the metering requirement, excluded accommodation
  and fuels and the billed-amount limit. Check the page date. The daily
  and annual pages are maintained separately. For annual household amounts
  use `qld-energy-rebates`. Never derive one rate from the other.
- Use `emergency` for Home Energy Emergency Assistance. Keep “up to” and the
  payment frequency with the emergency time window, bill responsibility,
  qualifying circumstances and reasons for ineligibility.
- Cite Queensland Government, source URL, page update date in Queensland
  (AEST), retrieval time in UTC, returned and total entries and all warnings.
  Report AUD as published. Give relevant `meta.conditions`. For partial
  results identify skipped rows and missing rebates. Current rates are
  unknown on old pages. Do not decide eligibility, calculate payments,
  collect personal details or submit applications.

© The State of Queensland 2026. [Copyright terms](https://www.qld.gov.au/legal/copyright)
specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise
stated. Credit the State of Queensland and retain the notice. Exclusions
include government logos, trademarks and third-party material. This lookup
selects amounts and conditions and normalises whitespace. See
[source notes](references/source-notes.md).
