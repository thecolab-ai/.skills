---
name: nz-farmside-broadband
description: "Read Farmside rural wireless broadband prices in New Zealand. Compare RBI 4G monthly plans with or without a home phone, data allowances, postage and contract terms. No address checks, add-on pricing or sign-ups."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Farmside"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://farmside.co.nz/broadband/rural-wireless-plans/"
  thecolab.allowed_domains: "farmside.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Farmside rural wireless broadband

Run from this directory to read the [RBI plans](https://farmside.co.nz/broadband/rural-wireless-plans/).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --phone yes --json
```

Use `--phone no` for broadband alone. Quote the NZD monthly price, contract
length, anytime data, cap overage where applicable, modem postage and return
condition together. Include the 4G coverage, fair use and emergency calling
caveats in `meta.notice`. Installation and early disconnection may cost extra.

Report the source link and UTC retrieval time. The cards give no effective
date. Flag any skipped plans. No open-term quotes, address availability,
data boosters, installation quotes, individual eligibility or discounts.

[Standard terms](https://farmside.co.nz/standard-terms/) clause 3.3 includes
GST unless otherwise stated. Clause 9.2 reserves service intellectual property
rights. No open licence or commercial reuse grant identified. Check permission
before redistribution. See [source notes](references/source-notes.md).
