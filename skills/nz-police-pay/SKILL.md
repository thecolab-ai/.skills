---
name: nz-police-pay
description: "Look up New Zealand Police recruit training, first year and average fifth year pay from New Cops. Shows published annual NZD salaries, subsidies, PCT payment, package totals and additional shift allowance, usual officer shifts and typical leave where listed. Excludes take-home pay, individual entitlements and salary scales."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "New Zealand Police"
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
  thecolab.source_url: "https://www.newcops.govt.nz/about-the-job/pay-benefits"
  thecolab.allowed_domains: "www.newcops.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Police recruitment pay examples

Read the [New Cops Pay and Benefits page](https://www.newcops.govt.nz/about-the-job/pay-benefits).
Run from this directory. Choose `training`, `first-year` or `fifth-year`,
or omit `--stage` for all examples. The stage also accepts spaces and
typographic dashes, for example `--stage "First–Year"`.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --stage first-year
```

- Quote the salary and published package separately in annual NZD.
  Training figures are annualised. Do not present them as the amount
  received over the training weeks. The fifth year is an average.
- Keep superannuation, insurance and PCT payments separate. The published
  regular income excludes the additional operational shift allowance.
  Preserve its percentage without calculating any additional amounts.
  Omitted components are unlisted and their value is unknown.
- `meta.usual_officer_shifts` and `meta.officer_leave_note` describe officers
  generally. Keep the public holiday qualification with the leave figures.
  College schedules and individual entitlements are unknown.
- Cite the page, its modification time (`latest_data`, Pacific/Auckland)
  and UTC retrieval time. The pay effective date is unknown. These are
  recruiting examples only. Avoid inferences about current contractual
  rates, eligibility, net income or overtime.
- Report `returned` versus `total` stages. When `partial` is true, name
  all the skipped stages as unknown. See [source notes](references/source-notes.md).

[New Zealand Police’s disclaimer](https://www.newcops.govt.nz/disclaimer)
says the information is general, asks readers to consult Police before
acting and disclaims liability for reliance on the site. Copyright New
Zealand Police. No open licence found. Check permission for redistribution
and commercial use. MIT covers the code.

New Cops robots.txt excludes /search/ but allows the public pay page.
