---
name: nz-home-office-rates
description: "Look up Inland Revenue's New Zealand home office square metre rate by tax year and the published rules on utilities, premises costs and depreciation. Business use of home only. No deduction calculation, eligibility or employee reimbursement rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.source_url: "https://www.ird.govt.nz/income-tax/income-tax-for-businesses-and-organisations/types-of-business-expenses/using-your-home-for-your-business"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# IRD home office rates

Read the [square metre rate table](https://www.ird.govt.nz/income-tax/income-tax-for-businesses-and-organisations/types-of-business-expenses/using-your-home-for-your-business)
for business use of a home in New Zealand.

```bash
python3 skills/nz-home-office-rates/scripts/cli.py
python3 skills/nz-home-office-rates/scripts/cli.py --year 2025 --json
```

Omit `--year` for the whole table or pass the March ending year. For example,
2025 selects 2024–2025. The printed pair `--year 2024-2025` and short
forms such as `--year 2024/25` and `--year 2024–25` also work. Add
`--json` to either lookup. The table covers
published tax years only. Never carry the latest value into another year.

Report NZD per square metre with the tax year, source URL, IRD page update
(`meta.latest_data`) and UTC retrieval timestamp. Keep the cost exclusions
and limitations in `meta.conditions` with the rate. `meta.household_notes`
gives general IRD notes on GST, mortgage interest and records. Keep
them separate from the square metre conditions. These are current page
notes. Historical rule versions are unavailable here. Do not calculate a
claim or infer eligibility.

Report any `meta.skipped` count and labels in `meta.skipped_rows`.
See [source notes](references/source-notes.md) for checks and errors.
Run `scripts/test_contract.py` with Python for offline tests or
`scripts/smoke_test.py` for fixtures and a live request.

Fixtures and results adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit derogatory or misleading use.
Branding, imagery and third-party material are excluded.
