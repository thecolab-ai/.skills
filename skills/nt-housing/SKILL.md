---
name: nt-housing
description: "Look up quarterly house and unit sales counts, median prices and rents reported by Northern Territory Treasury for Greater Darwin, Alice Springs, Katherine and Tennant Creek. Regional statistics only, no individual properties or estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Northern Territory Department of Treasury and Finance"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nteconomy.nt.gov.au/housing"
  thecolab.allowed_domains: "nteconomy.nt.gov.au,nt.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT regional housing medians

Read [NT Treasury's housing summary](https://nteconomy.nt.gov.au/housing) for
the quarter printed in its regional sections. The data comes from the Real
Estate Institute of the Northern Territory (REINT).

```bash
python3 scripts/cli.py --region "Alice Springs"
python3 scripts/cli.py --region Katherine --json
python3 scripts/cli.py --json
```

Choose Greater Darwin (includes Palmerston), Alice Springs, Katherine or Tennant
Creek by name. Matching ignores case, accents and quotes and treats dashes
as spaces. `--region Darwin` returns the **Greater Darwin** summary including
Palmerston. Always give that full geographic scope. Omit the filter for all four. This covers the
regional summary text on one page. It excludes embedded charts and individual
suburbs. No pagination is required.

- Give the quarter ending date (`meta.latest_data`), page update date, source
  and UTC retrieval time. NT calendar dates use ACST, UTC+09:30 year-round.
- Report house and unit median sale prices and rents in AUD. State the rent
  period only when the text gives it. Katherine's summary can omit the period.
  JSON null means unknown, including unpublished prices. Never infer zero.
- `house_sales` and `unit_sales` are published counts for the quarter. Zero
  requires an explicit zero or a statement of no sales. A sales count can be
  published even when the corresponding price is unavailable.
- Use only for historical figures. Low sales volumes can make regional medians
  volatile, particularly in Alice Springs, Katherine and Tennant Creek. These
  are no indication of today's asking prices or the value of a specific home.

JSON returns `meta` with total and matched regions, plus `results`. When a
regional summary fails checks, report `meta.skipped_count` and `meta.skipped`.
A query for an unreadable region fails. Errors
include exit 2 for unknown regions, 4 for blocking or throttling, 5 for network
failure and 6 for changed wording, incomplete figures or inconsistent dates.
See [source notes](references/source-notes.md) for cross-checks.

[NT Government copyright conditions](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restrict reproduction and reuse to permitted fair dealing (private study,
research, criticism or review), express Creative Commons licensing or permission.
No general commercial reuse licence was identified. Third-party rights may apply.

The economy site returned 404 for robots.txt and the NT government’s exclusions do not cover the housing page.
