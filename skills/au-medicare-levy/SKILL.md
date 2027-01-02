---
name: au-medicare-levy
description: "Look up Australian Medicare levy reduction income thresholds for singles and families, including SAPTO notes and per-child increases. Covers the year published by the ATO. No surcharge, eligibility decisions or calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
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
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.ato.gov.au/individuals-and-families/medicare-and-private-health-insurance/medicare-levy/medicare-levy-reduction/medicare-levy-reduction-for-low-income-earners"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Medicare levy reduction thresholds

Run from the repository root with Python 3.10+ and Sydney time zone data.
Each command reads one Australian Taxation Office page.

```bash
python3 skills/au-medicare-levy/scripts/cli.py single
python3 skills/au-medicare-levy/scripts/cli.py family --json
```

- [Single thresholds](https://www.ato.gov.au/individuals-and-families/medicare-and-private-health-insurance/medicare-levy/medicare-levy-reduction/medicare-levy-reduction-for-low-income-earners) are for taxable income.
  Quote the footnote about the separate rebate income limit for the
  seniors and pensioners tax offset (SAPTO).
- [Family thresholds](https://www.ato.gov.au/individuals-and-families/medicare-and-private-health-insurance/medicare-levy/medicare-levy-reduction/medicare-levy-reduction-family-income) are base family income amounts.
  Keep lower and upper increases **per dependent child** separate.
  Preserve the SAPTO qualification in `meta.sapto_note`. The family test
  also has individual income and family circumstances requirements.
- Report all returned categories. When a single-person amount is unreadable,
  label the answer partial and name the omitted category from
  `meta.skipped_categories`. Never reconstruct missing thresholds.
- Include the income year (July to June), AUD units, URL,
  page update date (`latest_data`) and UTC retrieval time. The published year
  can be the last completed year. Never substitute the current year.
- No eligibility determination, exemptions, levy calculation, surcharge or
  insurance rebate. Use `--json` with either command. Invalid options exit
  2, missing time zone 3, blocks or rate limits 4, network failures 5 and
  stale or changed data 6.

© Australian Taxation Office for the Commonwealth of Australia.
The [ATO copyright notice](https://www.ato.gov.au/individuals-and-families/medicare-and-private-health-insurance/medicare-levy/medicare-levy-reduction/medicare-levy-reduction-for-low-income-earners) allows copying, adaptation,
modification, transmission and distribution without suggesting endorsement
by the ATO or Commonwealth. See [source notes](references/source-notes.md).
