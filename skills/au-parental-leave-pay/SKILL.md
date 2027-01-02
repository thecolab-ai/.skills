---
name: au-parental-leave-pay
description: "Look up Australian Parental Leave Pay before tax per day and five-day week by leave financial year, maximum family days and partner reserved days by birth or adoption date. No personal estimates, claims, superannuation or eligibility decisions."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Services Australia"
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
  thecolab.source_url: "https://www.servicesaustralia.gov.au/how-much-parental-leave-pay-you-can-get?context=64479"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Parental Leave Pay

Read the [Services Australia schedules](https://www.servicesaustralia.gov.au/how-much-parental-leave-pay-you-can-get?context=64479)
from this directory with Python 3.10+ and time zone data. Each command
reads one page. Leave at least 10 seconds between requests.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py
```

- Quote the payment row for the financial year each day of leave falls
  in. Give AUD before tax per day and five-day week. Different rates can
  apply across 1 July.
- Use the birth or adoption date for family maximums and partner
  reservations. Reserved days are part of the family allocation.
  Single parents can share by approval. Separate limits and exemptions
  apply to days taken simultaneously. Multiple births count for one child.
  Pre-birth claim balances can change after proof.
- Preserve the period, measure, count, source URL, page revision
  (`latest_data`) and UTC retrieval time. If partial, report skipped
  and missing rows and avoid extending an earlier row over a gap.
  No leave planning, personal calculations or eligibility decisions.

Credit Services Australia, © Commonwealth of Australia. The [copyright
terms](https://www.servicesaustralia.gov.au/copyright?context=22) apply
CC BY 4.0 except where noted, excluding the Coat of Arms, logo, protected
names and symbols, Commonwealth trade marks, images and third-party material.
Data and fixtures are extracts with filtering and reformatting.
See [source notes](references/source-notes.md) for checks.
