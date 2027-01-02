---
name: nz-resident-withholding-tax
description: "Read New Zealand Inland Revenue resident withholding tax (RWT) tables on interest, default and no-IRD-number rates, company and trustee exceptions, joint accounts, and the dividend rate with imputation context. No rate selection, tax calculation, PIR or non-resident advice."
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
  thecolab.source_url: "https://www.ird.govt.nz/income-tax/withholding-taxes/resident-withholding-tax-rwt/using-the-right-rwt-tax-rate"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand resident withholding tax

Read [Inland Revenue’s RWT page](https://www.ird.govt.nz/income-tax/withholding-taxes/resident-withholding-tax-rwt/using-the-right-rwt-tax-rate)
for NZ tax residents earning interest or dividends from New Zealand investments.

```bash
python3 skills/nz-resident-withholding-tax/scripts/cli.py
python3 skills/nz-resident-withholding-tax/scripts/cli.py --json
```

Report `meta.notice`, including any age or future effective date warning.
Keep each section’s conditions with its rates. The two dated tables under
**All others** show total taxable income in NZD and RWT as a percentage of
interest. IRD gives no start date for the older table. Do not extrapolate it
back through earlier tax years or apply the table dates to the other sections.
Company rules include trustee and Māori authority exceptions. For dividends
include IRD’s imputation credit caveat. For joint accounts, report the
conditions in `meta.joint_accounts` when available. They are separate from
the dated bands. If bands are missing, report `meta.skipped_count` and
`meta.skipped_rows`. Never reconstruct a missing threshold or rate.
This lookup does not select a rate, check exemptions or calculate tax. Never enter an IRD number.

`meta.latest_data` is the page update. Dates use Pacific/Auckland and retrieval
time is UTC. The single page has no pagination. Totals count sections.
See [source notes](references/source-notes.md).

Output and fixture adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit misleading or derogatory use.
Branding, images and third-party material are excluded.
