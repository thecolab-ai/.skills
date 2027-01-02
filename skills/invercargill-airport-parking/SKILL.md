---
name: invercargill-airport-parking
description: "Look up Invercargill Airport car parking rates in New Zealand, including free pickup, short stays, additional day, one week, maximum stay, mobility passes, cashless payment, exit time and refunds. No calculator, availability or payment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland"
  thecolab.place: "invercargill"
  thecolab.category: "transport"
  thecolab.source_owner: "Invercargill Airport"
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
  thecolab.source_url: "https://invercargillairport.co.nz/new-parking-charges/"
  thecolab.allowed_domains: "invercargillairport.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Invercargill Airport parking charges

From this folder, read all published casual tariff bands in NZD and
the linked payment, exit and refund conditions. Check `meta.rules` for the
maximum stay without prior arrangement, mobility pass, vehicle and commercial
use conditions. These are selected terms. Missing conditions are unknown.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

Cite the [tariff](https://invercargillairport.co.nz/new-parking-charges/)
and [guidelines](https://invercargillairport.co.nz/parking-guidelines/),
as-at date, UTC retrieval time, readable count and any skipped bands.
Use Pacific/Auckland for the tariff period. Preserve both refund statements.
The minute bands share endpoints. Leave exact boundary cases and part-day
rounding unresolved. No fee calculation, space availability or transactions.

The guidelines use “4hsr” where the table says “4-24 hrs”. Preserve the
guideline wording alongside the tariff. One week appears only in the tariff.
The conditions prohibit commercial use of the car park. No open licence
or reuse grant for the data was identified. The airport also links its
[privacy policy](https://invercargillairport.co.nz/wp-content/uploads/privacy-policy-2021.pdf).
See [source notes](references/source-notes.md).
