---
name: au-super-rates
description: "Australian ATO superannuation guarantee percentages, Norfolk Island rates, maximum contribution bases and general concessional and non-concessional contributions caps by income year. No personal limits or payroll calculations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Taxation Office"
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
  thecolab.source_url: "https://www.ato.gov.au/tax-rates-and-codes/key-superannuation-rates-and-thresholds/super-guarantee"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian superannuation rates and caps

Look up one Australian income year (July to June) with Python 3.10+ from
the library root. Both `2026–27` and `2026/2027` work.

```bash
python3 skills/au-super-rates/scripts/cli.py guarantee 2026-27 --json
python3 skills/au-super-rates/scripts/cli.py guarantee 2025-26
python3 skills/au-super-rates/scripts/cli.py guarantee 2020-21 --json
python3 skills/au-super-rates/scripts/cli.py caps 2026-27 --json
```

- [Super guarantee](https://www.ato.gov.au/tax-rates-and-codes/key-superannuation-rates-and-thresholds/super-guarantee)
  lists percentages from 2002–03 and bases from 2021–22. The open-ended
  percentage row is available for its starting year. For percentage-only
  results, include `base_note`. Null base fields mean no published figure
  for that year on the page. Keep general and Norfolk Island
  percentages separate and preserve the pre-2016 column note. The maximum contribution base is an earnings limit.
  Through 2025–26 report the quarterly base, quarterly maximum payment and
  ordinary time earnings basis. From 2026–27 report the annual base and
  qualifying earnings basis. Never extrapolate a base from a percentage.
- [Contributions caps](https://www.ato.gov.au/tax-rates-and-codes/key-superannuation-rates-and-thresholds/contributions-caps)
  covers all-age general annual caps from 2017–18. Include the nil cap
  condition with the non-concessional amount. Report the separate lifetime
  CGT cap (`lifetime_cgt_cap_aud`) only as a lifetime limit. Carry-forward and bring-forward
  rules may change personal limits. No individual calculations or advice.
- Amounts preserve ATO formatting in AUD. Percentages are strings in percent
  units. Quote the income year and ATO page update date (`meta.latest_data`).
  Dates are calendar dates. Retrieval is UTC. One page per command returns
  one row for an exact year, with no paging or substitution.
  See [source notes](references/source-notes.md).

Report `meta.skipped_count` and `meta.skipped` whenever rows were skipped.

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by year
and normalise whitespace.
