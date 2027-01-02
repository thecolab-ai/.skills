---
name: new-plymouth-parking
description: "Check New Plymouth, New Zealand CBD car park and street parking charges, fee hours, time restrictions, meter payment options, mobility and SuperGold rules. Excludes real-time spaces, private car parks, ticket disputes and payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "taranaki"
  thecolab.place: "new-plymouth"
  thecolab.category: "transport"
  thecolab.source_owner: "New Plymouth District Council"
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
  thecolab.source_url: "https://www.npdc.govt.nz/services/transportation/parking/where-to-park-in-new-plymouth-cbd/"
  thecolab.allowed_domains: "www.npdc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Plymouth parking

Run from this folder. Use `charges` to read both [council price tables](https://www.npdc.govt.nz/services/transportation/parking/where-to-park-in-new-plymouth-cbd/).
An optional area substring searches the full location description,
including access streets. It ignores case, macrons, quote style and dash style.
Use `--area off-street` or `--area on-street` for one table. Both “carpark”
and “car park” work. Omit the filter for all rows.

```bash
python3 scripts/cli.py charges --area Courtenay
python3 scripts/cli.py charges --area Downtown --json
python3 scripts/cli.py supergold --json
```

- Quote the location and full NZD fee wording together. Include the
  exceptions in `meta.conditions`. Paid hours, opening hours and signed
  time limits can differ. A free space may have a time restriction.
  The courtesy period has exclusions. An access street match describes
  the listed car park. It does not establish a rate for that street.
- For payment questions include `meta.payment_notes` with `meta.payment_methods`
  and retain limits on coin acceptance. Use `meta.mobility` for general card
  rules and the dedicated concession page for combined SuperGold questions.
- If present, report `meta.skipped_count` and the names in `meta.skipped`.
  Treat those entries as unknown.
- Use `supergold` for the [dedicated concession rules](https://www.npdc.govt.nz/services/transportation/parking/where-to-park-in-new-plymouth-cbd/supergold-card-holders-benefits/).
  Retain limits, excluded car parks, display requirements and the rule
  about paid time for mobility users. Keep examples labelled in context.
  Do not calculate costs or decide eligibility.
- Report the page update time (`latest_data`, Pacific/Auckland), UTC
  retrieval and source URL. Each command reads one page. Report matches
  out of all area rows or concession sections. Availability and current
  signage are unknown. No payment, lease or dispute service.

[Website terms](https://www.npdc.govt.nz/terms-and-conditions/) allow
personal, informational and non-commercial use only. Other copying
or use requires written permission. Credit © New Plymouth District Council.

See [source notes](references/source-notes.md). Use `scripts/test_contract.py`
offline and `scripts/smoke_test.py` live. JSON uses `scripts/provenance.py`.
