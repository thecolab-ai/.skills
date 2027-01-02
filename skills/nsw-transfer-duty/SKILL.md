---
name: nsw-transfer-duty
description: "Australian property stamp duty in New South Wales. Read published general transfer duty brackets and premium residential duty rates by financial year from 2019-20. No calculation, concessions, purchaser surcharge or eligibility assessment."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Revenue NSW"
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
  thecolab.source_url: "https://www.revenue.nsw.gov.au/taxes-duties-levies-royalties/transfer-duty/understanding-transfer-duty/calculate-transfer-duty"
  thecolab.allowed_domains: "www.revenue.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW property transfer duty schedules

Read the published general brackets and premium residential threshold
together. Run from the skill folder.

```sh
python3 scripts/cli.py current
python3 scripts/cli.py 2021-22 --json
python3 scripts/cli.py 2023-24
```

- Use a July–June financial year from 2019-20 or `current` (Australia/Sydney).
  Both `2021–22` and `2021/2022` work. Keep the published `meta.rate_year_basis`
  with the year. It uses the contract date or, without a contract, transfer date.
- Return the full rate wording in AUD, including the minimum and any
  date-specific qualification. Keep schedules separate by `effective_from`.
  The 2021-22 page has a second schedule from February. The 2023-24 page
  has a dated minimum-duty exception in the first bracket.
- Distinguish general rates from the premium residential rate above its
  threshold. Mixed use and land over two hectares have additional rules.
  No calculation, property valuation, concession, exemption or surcharge
  determination is provided.
- Quote the year, source URL and page update date. Retrieval is UTC.
  Check `meta.complete_page` before describing a schedule as complete.
  Report `meta.skipped_count` and the affected bands in `meta.skipped` if
  any rate is unverifiable. Never infer a missing rate from adjacent rows.
  See [source notes](references/source-notes.md).

[Revenue NSW terms](https://www.revenue.nsw.gov.au/terms) permit unamended
personal, in-house or non-commercial use. Other uses, including alteration,
transmission or commercial reproduction, require written permission.
Branding is excluded. © State of New South Wales.

Revenue NSW’s robots.txt excludes /search, outside this lookup.
