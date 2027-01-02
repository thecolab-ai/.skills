---
name: au-postcode-income
description: "Australian postcode median and average taxable income in AUD and individual counts from ATO Taxation statistics 2023–24, Table 8. Covers 2003–04 and 2013–14 to 2023–24. No household income, wages, current estimates or personal tax calculations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Taxation Office"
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
  thecolab.source_url: "https://data.gov.au/data/dataset/taxation-statistics-2023-24/resource/4db4ef74-bd3e-47d0-a56e-29659f812c8a"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ATO taxable income by postcode

Read [Individuals Table 8](https://data.gov.au/data/dataset/taxation-statistics-2023-24/resource/4db4ef74-bd3e-47d0-a56e-29659f812c8a) from
[Taxation statistics 2023–24](https://www.ato.gov.au/about-ato/research-and-statistics/in-detail/taxation-statistics/taxation-statistics-2023-24/statistics-in-taxation-statistics-2023-24/individuals-statistics-for-taxation-statistics-2023-24).
This downloads a fixed historical edition. It cannot check for newer editions.
Run from the library root with Python 3.10+.

```bash
python3 skills/au-postcode-income/scripts/cli.py 0800 --year 2023-24 --json
python3 skills/au-postcode-income/scripts/cli.py 2600 --year 2003-04
python3 skills/au-postcode-income/scripts/cli.py 6872
```

- Supply four digits. The state or territory is the ATO's label.
  Omit the year for all 12 published income years (2003–04 and 2013–14 to
  2023–24). `returned` and `total` count years including missing entries.
  One download covers the full table. Report year, individual count,
  median and average taxable income in AUD, edition, source and UTC retrieval.
- Include the relevant `coverage` notes. The ATO may group or omit data.
  `na` becomes null and means unavailable. An absent postcode returns an
  error. Never impute figures or treat individual taxable income as wages,
  household income or an estimate for a person.
- The 2023–24 figures cover returns processed by 31 October 2025 and
  may be incomplete. The reporting basis and postcode coverage changed
  over time. See [source notes](references/source-notes.md).

Credit the Australian Taxation Office, Taxation statistics 2023–24, under
[CC BY 2.5 Australia](https://creativecommons.org/licenses/by/2.5/au/).
Link the resource and licence and identify changes. Results select years,
normalise whitespace, restore leading zeros and mark unavailable values.
