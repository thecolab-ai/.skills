---
name: vic-licence-fees
description: "Australian driver licence fees in Victoria. Read VicRoads full, learner and P licence fees, renewals, replacements, conversion appointments and car test prices. No personal quote or eligibility decision."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "VicRoads"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.vicroads.vic.gov.au/licences/licence-fees/driver-licence-fees"
  thecolab.allowed_domains: "www.vicroads.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria driver licence fees

Run from the skill folder. Select one of the two VicRoads pages.

```bash
python3 scripts/cli.py full
python3 scripts/cli.py learner --json
```

- **full** lists new, renewal and reissue fees, replacement and changes,
  and the interstate or overseas licence verification appointment fee.
  A reissue charge may also apply.
- **learner** lists learner permits and probationary licences, plus car
  learner permit, hazard perception and practical driving test fees.
  Motorcycle and heavy vehicle test prices come from other providers.
- Quote the relevant section, item, requirement, amount in AUD, conditions
  and footnotes. Keep first and later attempts, online and in-person tests,
  and test and appointment charges separate. Use only published totals.
  Do not compute a bill or decide eligibility for a waiver or discount.
- Include the page URL, UTC retrieval time and fee block edit dates.
  Effective dates are unknown. JSON returns all rows for the page and
  conditions in `meta.conditions`. `latest_data` is the latest edit to
  a fee block on that page. See [source notes](references/source-notes.md).

© VicRoads. The [terms of use](https://www.vicroads.vic.gov.au/website-terms/copyright-and-disclaimer)
permit personal or non-commercial use only. Acknowledge VicRoads as copyright
owner. Do not charge a third party, make the material available for commercial
value or use it in a way that adversely affects VicRoads.
