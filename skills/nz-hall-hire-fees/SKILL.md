---
name: nz-hall-hire-fees
description: "Look up New Zealand community hall and venue hire fees for Kāpiti Coast, Ruapehu and Mackenzie. Includes published hourly, session and daily charges, bonds, cleaning and cancellation conditions. No quotes, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,manawatu-whanganui,wellington"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Kāpiti Coast, Ruapehu and Mackenzie district councils"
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
  thecolab.source_url: "https://www.kapiticoast.govt.nz/services/fees-and-charges/service-fees-and-charges/facilities-charges/hall-hire-charges/"
  thecolab.allowed_domains: "www.kapiticoast.govt.nz,www.ruapehudc.govt.nz,www.mackenzie.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Council hall hire fees

Read a council's schedule from this directory. Each command accepts
`--json`. A quoted full council name such as "Kāpiti Coast District Council"
also works, with or without macrons. The Kāpiti site refuses some
cloud servers. Use a home connection if blocked.

```bash
python3 scripts/cli.py kapiti --json
python3 scripts/cli.py ruapehu
python3 scripts/cli.py mackenzie --json
```

- Kāpiti covers hourly hall rates and the hall extras table. Include
  the bond, cancellation, payment and lost key conditions. The separate
  popup and food truck table is outside scope.
- Ruapehu lists charges across council halls. Include minimum hours,
  compulsory cleaning, refundable deposits and the full casual hire
  wording. Commercial charges can be on request. The year comes from
  the schedule linked next to the table. Allow at least seven seconds
  between requests.
- Mackenzie includes Albury Hall, Lake Tekapo Community Hall, Mackenzie
  Community Centre and Twizel Events Centre. Numbers following user
  categories refer to definitions in `conditions`. Keep each venue’s own
  pre-booking threshold. Albury has no separate definition, so its
  regular-user threshold is unconfirmed. Albury's session header
  and hourly row wording differ. Report both and leave unclear units
  unresolved. Keep kitchen and furniture conditions with the prices.

Cite the council, copyright, URL, NZD, July–June fee year
(`latest_data`, Pacific/Auckland), `page_updated` if known and UTC
retrieval time. Keep `venue`, `basis`, `charge` and `fee_nzd` together
with relevant `conditions`, including GST. Report `returned` out of `total`
charges and name any `skipped` when `partial`. Unreadable fees are unknown.
One unpaged lookup per request. No bill calculation, availability or
booking functions. See [source notes](references/source-notes.md).

## Reuse

- [Kāpiti](https://www.kapiticoast.govt.nz/legal-notices/copyright-and-conditions-of-use/)
  reserves copyright. Use as permitted by the Copyright Act 1994. Substantial
  republication requires prior written permission.
- [Ruapehu](https://www.ruapehudc.govt.nz/terms-and-conditions)
  permits copying, printing or downloading government material.
  Third-party material requires separate authorisation.
- [Mackenzie](https://www.mackenzie.govt.nz/pages/terms-of-use)
  permits personal non-commercial use with source and copyright acknowledged.
  Reproduce accurately, avoid derogatory or misleading use and respect
  third-party rights.

An expired schedule carries a warning and its published July–June fee year.
