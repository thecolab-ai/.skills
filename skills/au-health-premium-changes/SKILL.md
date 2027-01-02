---
name: au-health-premium-changes
description: "Australian private health insurance premium changes by insurer and year, alongside the published industry average. Covers the department’s 1997 to 2026 workbook only. No individual policy quotes, premium predictions, rebates or current fund status."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Government Department of Health, Disability and Ageing"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.health.gov.au/resources/publications/average-annual-price-changes-in-private-health-insurance-premiums"
  thecolab.allowed_domains: "www.health.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian private health insurance premium changes

Read the [department's historical publication](https://www.health.gov.au/resources/publications/average-annual-price-changes-in-private-health-insurance-premiums)
from the library root with Python 3.10+. The CLI downloads the linked
spreadsheet for the 17 February 2026 edition each time. This fixed edition
ends in 2026. Never present it as a check for newer publications.

```bash
python3 skills/au-health-premium-changes/scripts/cli.py 2026 --match BUPA --json
python3 skills/au-health-premium-changes/scripts/cli.py 2025 --match onemedifund
python3 skills/au-health-premium-changes/scripts/cli.py 1997 --match CUA
```

- Supply a calendar year from 1997 through 2026. Match part of the insurer
  name or a trading name printed in a footnote. Matching ignores case,
  accents and quote style, treats dashes as spaces and accepts “and” for “&”.
  Omit the filter for all 35 rows. No paging. Include the number returned
  and total. Report any skipped rows from `meta.skipped`. A missing match
  in a partial workbook is unknown.
- `membership` and `profit_status` are labels from the 2026 edition.
  They do not establish status in the selected year or today.
- Report the average annual premium change and the published industry
  average for that year, both percentages. A dash means no figure shown
  (`null`). A displayed zero is distinct. An individual policy change can
  be higher or lower. These data cannot confirm current insurer status,
  policy availability or an individual renewal date.
- Include the year, source, edition and UTC retrieval time. See
  [source notes](references/source-notes.md) for workbook checks.

The [department's copyright notice](https://www.health.gov.au/using-our-websites/copyright)
permits unaltered reproduction for personal or internal organisational use.
Commercial use is prohibited. Retain the copyright notice and all disclaimers
with reproductions. Third-party rights and statutory exceptions apply.

The health department’s robots.txt does not exclude this workbook or set a crawl delay.
