---
name: au-nz-migration
description: "Find quarterly migration between Australia and New Zealand and year-ended totals for NZ citizens, non-NZ citizens and everyone. Stats NZ and ABS estimates of people changing residence, excluding short visits and visa counts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "Stats NZ"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.stats.govt.nz/topics/migration/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Migration between Australia and New Zealand

Use the latest International migration release under [Stats NZ
migration](https://www.stats.govt.nz/topics/migration/). This site
refuses some cloud servers. Run from a home connection. Allow ten seconds
between requests including consecutive runs.

```bash
python3 scripts/cli.py --quarter latest
python3 scripts/cli.py --year-ended 2026-Q1 --json
```

- Omit filters for all quarters, newest first. Choose one `--quarter`
  or a four-quarter sum with `--year-ended`. Both accept `latest` or
  YYYY-Q1 through YYYY-Q4 (March, June, September and December ends).
- Report the period of the trans-Tasman data. It can lag the monthly
  release by several quarters. Include the revision warning, source URL,
  New Zealand publication time and UTC retrieval time.
- Values count people changing residence. `au_to_nz` uses Stats NZ
  arrivals and `nz_to_au` uses Australian Bureau of Statistics arrivals.
  A negative `net_to_nz` is a net loss from NZ to Australia.
- Use the published All series for totals. Non-NZ citizens include many
  nationalities. Figures adjust for unknown previous residence and can
  differ due to rounding. Annual sums may differ from rounded headlines.
- Report skipped quarters and citizenship groups on partial results. A
  group with a missing quarter has no annual total for that window. Flag
  stale data if the release is over 60 days old or the latest observation
  is more than four quarters behind the current quarter.
- Exit 2 indicates invalid or unavailable periods, 3 missing time zone
  data, 4 blocked or rate limited, 5 network failure and 6 unverifiable data.

Based on Stats NZ data, including estimates from ABS. [Stats NZ copyright
terms](https://www.stats.govt.nz/about-us/copyright/) allow reuse under
CC BY 4.0 with attribution, except photos, graphics, logos and material
with specific terms. Results select series and optionally sum quarters.
See [source notes](references/source-notes.md).

Stats NZ asks for at least 10 seconds between requests in robots.txt.
