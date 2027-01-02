---
name: au-default-market-offer
description: "Look up Australian Default Market Offer (DMO) annual electricity comparison prices and benchmark usage by network for NSW, SA and south-east Queensland. Use for residential and small business flat-rate and time-of-use reference prices from the AER. Excludes bill estimates, individual tariffs and other jurisdictions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,qld,sa"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Energy Regulator (AER)"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.aer.gov.au/industry/retail/default-market-offer"
  thecolab.allowed_domains: "www.aer.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Default Market Offer annual comparison prices

Use the Python 3 standard-library CLI for the [AER's annual DMO tables](https://www.aer.gov.au/industry/retail/default-market-offer).

```bash
python3 skills/au-default-market-offer/scripts/cli.py
python3 skills/au-default-market-offer/scripts/cli.py --zone energex --customer residential --json
```

- Choose `--zone ausgrid`, `endeavour` or `essential` for NSW, `energex` for
  south-east Queensland or `sapn` for South Australia. Without a zone
  filter both tables cover all five networks.
- Choose `--customer residential` or `small-business`, or omit for both.
- Quote the network, customer class, effective dates and annual benchmark
  usage (kWh/year) with each annual price (AUD/year). Keep the AER's full
  `other_tariffs` label. The residential grouping includes the Solar Sharer
  Offer. The small business grouping differs.
- These benchmarks do not predict or cap an individual bill. The CLI
  excludes daily supply charges and per-kWh tariff caps.

[AER copyright](https://www.aer.gov.au/disclaimer-copyright) permits reuse
of AER-owned material under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
excluding the Commonwealth Coat of Arms, logos and third-party material.
Credit AER © Commonwealth of Australia. The CLI filters and reformats the
published tables. The fixture trims the 2026–27 page. See
[source notes](references/source-notes.md) for validation and tests.
