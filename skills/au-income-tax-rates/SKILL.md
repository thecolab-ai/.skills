---
name: au-income-tax-rates
description: "Look up Australia's ATO individual income tax brackets and tax-on-income wording for an explicit income year from 2019–20. Covers full-year Australian residents, foreign residents and working holiday maker tables where published. No tax calculation, residency assessment, PAYG withholding or advice."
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
  thecolab.source_url: "https://www.ato.gov.au/tax-rates-and-codes/tax-rates-australian-residents"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian individual income tax schedules

Use the Python 3.10+ CLI with Australia/Sydney time zone data from the
library root. Supply the published category and income year explicitly.
Use `YYYY-YY`, starting with 2019-20. Each request reads one ATO page.

```bash
python3 skills/au-income-tax-rates/scripts/cli.py rates resident 2026-27 --json
python3 skills/au-income-tax-rates/scripts/cli.py rates foreign 2026-27
python3 skills/au-income-tax-rates/scripts/cli.py rates working-holiday 2025-26 --json
```

- Quote the table caption, applicability notes, taxable income bands and tax
  text together. Use `--json` for `meta` and all matching bands in `results`.
  Preserve the source wording for cents per dollar, base amounts and thresholds.
  All dollar amounts are AUD.
- `resident` covers full-year Australian tax residents entitled to the full
  tax-free threshold. The table excludes the Medicare levy and surcharge.
  `foreign` is the full-year foreign resident schedule. `working-holiday`
  has separate visa and residency conditions. Preserve both alternatives
  in `meta.applicability`. Never classify a person or calculate an amount.
- The ATO pages can cover different years. An unavailable year is an error.
  Never substitute a different year or category. `meta.income_year` identifies
  the schedule. `meta.latest_data` is the page's calendar update date and
  `retrieved_at` is UTC. The tables have no time of day or paging.
- See [source notes](references/source-notes.md) for links, checks and exit
  codes. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py`
  for fixtures and one live lookup from this skill folder.

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Fixtures retain two
tables and accompanying notes per page with whitespace trimmed.
