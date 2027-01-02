---
name: nz-skinny-mobile
description: "Check Skinny New Zealand prepay mobile prices, data, reduced speeds, renewal terms, minutes and texts by pack period. Includes weekly, four-week and upfront 52-week plan cards. No purchase, promotion eligibility, account details, roaming or broadband."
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
  thecolab.source_url: "https://www.skinny.co.nz/pricing/plans"
  thecolab.allowed_domains: "www.skinny.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Skinny prepaid mobile plans

Read [Skinny’s plan cards](https://www.skinny.co.nz/pricing/plans) in New Zealand.

```bash
python3 skills/nz-skinny-mobile/scripts/cli.py
python3 skills/nz-skinny-mobile/scripts/cli.py --period 52-week --json
```

Omit `--period` for all cards or use `7-day`, `4-week` or `52-week`.
Filtering happens locally. The response counts all cards and returned cards.
Report `meta.skipped` and `meta.skipped_names` when a card fails verification.

- Quote the NZD pack price and period separately from the allocation period.
  A 52-week pack is paid upfront and refreshed in 13 allocations. Shorter
  plans auto-renew with sufficient credit unless cancelled. `heading` is the
  displayed pack label. `inclusions` describes each allocation. Quote
  `reduced_speed_max_mbps` only when present. A null value gives no
  numeric speed limit.
- Include `meta.notes`, any badge, speed limitations and bonus conditions.
  Prices have no effective date. `latest_data` is null. Cite the URL and
  UTC retrieval timestamp. Promotion validity is unknown even when a badge
  has a day and month. Never infer a year, eligibility or a combined allowance.
- The four-week small print limits the offer to new mobile customers and
  excludes Skinny direct customers. Some rollover labels on special offers
  are absent from the general rollover list. Report the label as displayed
  and leave actual rollover entitlement unknown. Calls and texts are for
  standard use from NZ. Fair use and network traffic management can apply.

© Skinny, all rights reserved. [Skinny terms](https://www.skinny.co.nz/skinny-terms/)
and [offer terms](https://www.skinny.co.nz/skinny-terms/offer-terms/) apply.
The terms hub requires JavaScript. No open licence or commercial reuse grant
was verified. Confirm permission before reuse. See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for fixtures and one live request.
