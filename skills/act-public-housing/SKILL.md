---
name: act-public-housing
description: "Check Canberra, Australia public housing and transfer waiting lists for ACT approved applications and average days by priority, high needs or standard category. Dated quarterly figures only. Excludes individual queue positions, eligibility and predicted waits."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "ACT Health and Community Services Directorate"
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
  thecolab.source_url: "https://www.act.gov.au/housing-planning-and-property/public-housing/waiting-lists-for-public-housing"
  thecolab.allowed_domains: "www.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT public housing waiting lists

Read the [ACT Government quarterly waiting lists](https://www.act.gov.au/housing-planning-and-property/public-housing/waiting-lists-for-public-housing) for public housing and transfers in Canberra.

```bash
python3 skills/act-public-housing/scripts/cli.py
python3 skills/act-public-housing/scripts/cli.py --category high-needs --json
```

- Omit the category for both complete tables. Choose `priority`, `high-needs` or `standard` to see the corresponding pair of entries. The published spelling `--category "High needs"` also works. Keep housing and transfers separate.
- Give counts of approved applications and average waiting times in days for the named categories. Averages are a guide only. Missing or unreadable averages are null. Report the notice naming affected categories. When rows are skipped, include the count and names from `skipped_count` and `skipped`. The two published totals still include all categories. Individual waits, number of people, application status and queue positions are unknown.
- Give the waiting list date (`as_at`, ACT calendar, Australia/Sydney), separate page modification timestamp, UTC retrieval time, source URL and matched/total rows. JSON includes `paging_complete` and a `stale` warning when figures are over 125 days old.
- Invalid input exits 2, missing time zone 3, blocked or unavailable source 4 or 5, unverifiable tables 6. See [source notes](references/source-notes.md).

© Australian Capital Territory, Health and Community Services Directorate. Data and trimmed fixture reformatted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [ACT copyright terms](https://www.act.gov.au/copyright) exclude third-party material and separately restricted content.

[ACT robots.txt](https://www.act.gov.au/robots.txt) sets `Crawl-delay: 20`.
Wait at least 20 seconds between requests to www.act.gov.au.
