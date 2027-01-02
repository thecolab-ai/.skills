---
name: nz-asb-credit-cards
description: "Read ASB New Zealand personal Visa card purchase and cash advance rates, annual card fees and the advertised foreign currency fee statement. The comparison has no effective date. No business cards, offers, advice or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "ASB Bank Limited"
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
  thecolab.source_url: "https://www.asb.co.nz/credit-cards"
  thecolab.allowed_domains: "www.asb.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ASB personal Visa credit cards

Read all four cards in [ASB’s NZ comparison](https://www.asb.co.nz/credit-cards).
Run from the library root.

```bash
python3 skills/nz-asb-credit-cards/scripts/cli.py
python3 skills/nz-asb-credit-cards/scripts/cli.py --json
```

Include the source URL, UTC retrieval time and `meta.notice`. The comparison
does not date the listed rates or fees. `latest_data` is null and freshness
is unknown. ASB says rates and fees are subject to change and credit criteria
and terms apply.

- `purchase_pa` and `cash_advance_pa` are advertised percentages per annum.
  `annual_card_fee_nzd` is the published annual card fee in NZ dollars.
  Separate cash advance, service and other fees may apply.
- Preserve the scope of the foreign currency statement. It does not cover
  transactions on linked cheque or savings accounts. See [ASB rates and
  fees](https://www.asb.co.nz/credit-cards/interest-rates-fees.html).
- No business cards, promotional rates, interest calculations, rewards
  comparisons, applications or eligibility checks. No login or card details.
  Report any warning naming cards withheld because of hidden or struck
  content. See [source notes](references/source-notes.md).

[ASB terms and conditions](https://www.asb.co.nz/documents/terms-and-conditions.html)
include the Credit Card Conditions of Use. No open licence or commercial
reuse permission identified. Credit ASB Bank Limited and confirm permission
before redistribution. The fixture uses synthetic rates and fee examples.

[www.asb.co.nz robots.txt](https://www.asb.co.nz/robots.txt)
disallows automated access sitewide for many named scrapers and clients,
including Python-urllib, httplib, `*Fetch*` and Wget. This skill uses urllib
through nzfetch. Check that your use is permitted before running it.
