---
name: nz-overseas-student-loans
description: "Look up New Zealand IRD student loan minimum repayments for people living overseas. Returns published loan balance bands, September and March amounts and assessment conditions. No individual balances, repayment calculations, interest rates or NZ payroll deductions."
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
  thecolab.source_url: "https://www.ird.govt.nz/student-loans/living-overseas-with-a-student-loan/repaying-my-student-loan-when-i-live-overseas"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Overseas student loan repayments

Use [Inland Revenue's overseas repayment table](https://www.ird.govt.nz/student-loans/living-overseas-with-a-student-loan/repaying-my-student-loan-when-i-live-overseas)
to give the published minimums for overseas-based borrowers.

```bash
python3 skills/nz-overseas-student-loans/scripts/cli.py
python3 skills/nz-overseas-student-loans/scripts/cli.py --json
```

Return the six NZD bands with their column headings, notice and assessment
conditions. Some boundaries appear twice. Keep both rows and never infer
someone's obligation from their current balance. IRD uses different dates
for new and continuing overseas borrowers. A falling balance does not
necessarily reduce the minimum.

Keep the March column as printed. Its heading describes a total, while
the lowest band says “remaining half”. Never add the columns. Dates are
general NZ dates and can change on an assessment. A repayment suspension
may apply. Use nz-pay-rules for published interest and NZ payroll rates.

The single table has no pagination. `meta.latest_data` is the NZ page
update date. Retrieval time is UTC. Report errors as unknown.
See [source notes](references/source-notes.md).

Output and fixture adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit misleading or derogatory use.
Branding, images and third-party material are excluded.
