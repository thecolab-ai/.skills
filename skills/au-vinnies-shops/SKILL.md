---
name: au-vinnies-shops
description: "Find Vinnies op shop and depot addresses in Australia by name or postcode in the ACT and surrounds, NSW, QLD, SA, TAS and VIC. Read a branch’s displayed weekday hours and public holiday note. Excludes WA, NT, live open status and donation eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic,qld,sa,tas,act"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "St Vincent de Paul Society Australia"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.vinnies.org.au/vinnies-shops"
  thecolab.allowed_domains: "www.vinnies.org.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Vinnies shops in Australia

Search a regional directory with ACT, NSW, QLD, SA, TAS or VIC. The ACT
directory includes surrounding NSW towns. Search both directories for
border towns. Entries include depots and other sites alongside op shops.

```bash
python3 scripts/cli.py QLD --find 4178
python3 scripts/cli.py NSW --find "Woy Woy"
python3 scripts/cli.py QLD --shop vinnies-wynnum --json
```

- A four-digit postcode matches exactly. Text searches part of the name
  or street address including suburb. Use a returned slug with the same
  region for hours. Results cover the selected directory only. No paging.
- Quote the name, address, link, retrieval time (UTC) and holiday field
  alongside any hours. `latest_data` is the latest matched page modification
  in the sitemap. It does not date the schedule. The site gives weekdays
  without calendar dates. These displays can incorporate temporary changes.
  Do not project them onto another week or infer opening now.
- Times use the branch's local clock including daylight saving where applicable.
  Queensland stays on AEST. A blank holiday note is unknown. Preserve vague
  wording without interpreting it as open or closed. Check the linked page
  for further notices. Donation acceptance and stock are unknown.

## Terms

© St Vincent de Paul Society. The [national terms](https://www.vinnies.org.au/national-council/terms-of-use)
and [NSW terms](https://www.vinnies.org.au/nsw/about-us/terms-of-use)
permit fair, lawful non-commercial use subject to council conditions.
Keep content, copyright and proprietary notices intact. Third-party material
requires permission. This skill excludes [NT](https://www.vinnies.org.au/nt/about-us/nt-policies/northern-territory-terms-of-use)
and [WA](https://www.vinnies.org.au/wa/policies/terms-conditions) due to their
automated tool restrictions. See [source notes](references/source-notes.md).
