---
name: nz-kogan-mobile
description: "Read Kogan Mobile New Zealand monthly and 365-day prepay prices, data allowances, call and text inclusions and advertised offer terms for private non-commercial use. No legacy renewals, eligibility decisions, purchases or account access."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Kogan Mobile NZ"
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
  thecolab.source_url: "https://koganmobile.co.nz/"
  thecolab.allowed_domains: "koganmobile.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# Kogan Mobile NZ prepay prices

For personal, non-commercial viewing of [prepay plans](https://koganmobile.co.nz/).
One public page. No checkout, login or availability check.

```bash
python3 skills/nz-kogan-mobile/scripts/cli.py
python3 skills/nz-kogan-mobile/scripts/cli.py --term monthly --json
python3 skills/nz-kogan-mobile/scripts/cli.py --term 365 --json
```

Give the full NZD price and GB for the displayed period. Monthly means a
calendar month. The 365-day option shows **total** GB with an upfront or
monthly allocation choice. The advertised monthly dollar equivalent is
for comparison. Give the full upfront price and keep monthly GB separate.
Use `meta.plan_conditions` for payment, standard calls and texts from NZ,
and data expiry. Use `offer.vouchers_stack` only when present.
Existing customers may have legacy terms.

Label deals past the purchase cutoff as historical. For deals, include the previous advertised price, audience, purchase cutoff,
voucher expiry and renewal conditions. Present these as advertised offers
only. They can sell out or change. No verified GST basis, stock, price update
date or eligibility. Include retrieval time (UTC) and the source. Deadlines
use Pacific/Auckland. Totals cover the monthly and annual tabs, excluding
repeated deal cards. If partial, report the count and names in `meta.skipped`
across both tabs. See [source notes](references/source-notes.md).

[Kogan Mobile website terms](https://koganmobile.co.nz/legal/website-terms-conditions/)
allow personal non-commercial viewing only. No copying, publication, distribution,
commercial exploitation or other reuse of site content without prior written
consent. No open licence. [Plan terms](https://koganmobile.co.nz/legal/prepay-plan-details/)
also restrict plans to personal use.
