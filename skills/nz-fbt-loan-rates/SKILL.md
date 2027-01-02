---
name: nz-fbt-loan-rates
description: "Read New Zealand Inland Revenue prescribed fringe benefit tax (FBT) interest rates for low-interest employee loans by date, including historical periods and announced changes. No tax calculation, loan quote or advice."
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
  thecolab.source_url: "https://www.ird.govt.nz/employing-staff/deductions-from-other-payments/fringe-benefit-tax/types/low-interest-loans/prescribed-interest-rates"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ fringe benefit tax loan interest rates

Use [IRD’s prescribed interest rates](https://www.ird.govt.nz/employing-staff/deductions-from-other-payments/fringe-benefit-tax/types/low-interest-loans/prescribed-interest-rates)
for the published low-interest employee loan table. Omit the date for
the whole table or supply one day in the quarter of interest.

```bash
python3 skills/nz-fbt-loan-rates/scripts/cli.py
python3 skills/nz-fbt-loan-rates/scripts/cli.py --on 2026-12-31 --json
python3 skills/nz-fbt-loan-rates/scripts/cli.py --on 2027-01-01 --json
```

- Report the printed period and `rate_percent` together. The newest period
  can start in the future. `through` is inclusive, or null if IRD says
  “From” without an end. The lookup stops at the later of the current
  quarter and the quarter beginning with the last announced change.
- IRD reviews quarterly and can reduce the rate for the current quarter.
  Retain `meta.notice` and use `meta.rate_changes` for IRD’s timing
  conditions on increases and reductions. No personal or employer inputs,
  borrowing costs,
  taxable benefit calculations or assessments.
- Dates use Pacific/Auckland. `meta.latest_data` is the page update and
  retrieval is UTC. One page contains all `published` periods.
  `returned` counts matches. Report `meta.skipped` and `meta.skipped_rows`
  when a period is unreadable. See [source notes](references/source-notes.md).

Output and fixture adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit misleading or derogatory use.
Branding, images and third-party material are excluded.
