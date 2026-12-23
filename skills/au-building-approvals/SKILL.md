---
name: au-building-approvals
description: "Find Australian monthly dwelling approvals and private sector house approvals by state or territory, including seasonally adjusted and trend counts and monthly percentage changes. No individual permits, starts or completions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "housing"
  thecolab.source_owner: "Australian Bureau of Statistics"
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/industry/building-and-construction/building-approvals-australia/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian dwelling approvals

Use the latest ABS Building Approvals release for dwelling unit counts
and monthly percentage changes. Run from the skill folder.

```bash
python3 scripts/cli.py --state NSW --json
python3 scripts/cli.py --state ACT --json
```

Choose NSW, VIC, QLD, SA, WA, TAS, NT, ACT or AUS. Omit the state filter
for all nine rows. Use the published Australia row for national figures.

- Report the reference month (`meta.latest_data`), geography, series and
  units together. Keep trend and seasonally adjusted estimates separate.
  `monthly_change_pct` is the published percentage change from the previous
  month. Approvals do not establish construction starts or completions.
- Private sector houses are a subset of total dwelling units. Null means
  unpublished. Neither series reports private house estimates for Tasmania,
  NT or ACT. The seasonally adjusted series also omits total dwelling units
  for NT and ACT. Never replace these with zero or substitute a trend figure
  without labelling it.
- Cite the ABS source, release date and UTC retrieval time. The release
  schedule uses Australia/Sydney time (AEST or AEDT). The next scheduled
  release can include revisions. `meta.total` counts source rows.

Credit Australian Bureau of Statistics, [Building Approvals, Australia](https://www.abs.gov.au/statistics/industry/building-and-construction/building-approvals-australia/latest-release).
Tables filtered and reformatted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The [ABS copyright notice](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
excludes logos, trade marks, third-party material and other exceptions.
See [source notes](references/source-notes.md).
