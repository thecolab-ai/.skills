---
name: nz-skinny-broadband
description: "Read Skinny New Zealand broadband plan prices, data allowances, modem and installation fees and published average downloads for 4G wireless, fibre and copper. Separate usual charges from conditional discounts. No address checks, orders, promotions or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Skinny"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.skinny.co.nz/broadband"
  thecolab.allowed_domains: "www.skinny.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Skinny broadband

Read the public [Skinny broadband cards](https://www.skinny.co.nz/broadband).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --service fibre --json
```

- Omit `--service` for all plans or choose `wireless`, `fibre` or `copper`.
  Filters run locally on one unpaged list. No address or account required.
- Report usual NZD price first. Wireless bills per 30 days, fixed lines per
  month. Include the discount conditions if quoting a lower amount. Fixed
  line “From” pricing includes a limited BYO modem discount. Never present
  this as a total cost. Report `fees_nzd` separately. The modem price is for
  a supplied modem. Shipping is separate even on the 12-month term.
  No free periods, eligibility checks or setup quotes.
- Prices are undated. Cite the page and UTC retrieval time. MBNZ months
  refer only to national peak-time average download speeds. They cannot
  predict a household's speed. The ADSL image needs a second GET for
  copper or all plans. A changed or unavailable graphic means unknown speed.
  Report null fields as unknown. Include `meta.conditions`, `skipped` and
  `skipped_names` when reporting partial coverage.
- [Skinny terms](https://www.skinny.co.nz/skinny-terms/) apply. The plan page
  lists fair use for unlimited wireless and early termination charges for
  twelve-month plans. The terms hub requires JavaScript. No open licence
  or commercial reuse grant identified. Confirm permission before reuse.
  See [source notes](references/source-notes.md).
