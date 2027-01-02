---
name: northland-airport-parking
description: "Look up Northland airport parking rates, free periods, caps and payment options for Kerikeri (Bay of Islands, KKE) or Whangārei (WRE), including WRE gate hours and lost-ticket fees. No stay calculations, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.category: "transport"
  thecolab.source_owner: "Bay of Islands Airport and Whangarei District Airport"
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
  thecolab.source_url: "https://www.bayofislandsairport.co.nz/parking-transfers"
  thecolab.allowed_domains: "www.bayofislandsairport.co.nz,whangareiairport.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland Airport Parking

Read the airport's public car park rates from this skill directory.

```sh
python3 scripts/cli.py Kerikeri
python3 scripts/cli.py "Bay of Islands Airport" --json
python3 scripts/cli.py WRE --json
```

Choose KKE (Kerikeri, Bay of Islands) or WRE (Whangārei, Whangarei).
Full airport names also work, including Whangārei District Airport.
Return each stay band with its printed price, unit and cap. Assume NZD.
Include GST information where stated and the WRE gate hours, exceptions
and release fee together when discussing after-hours access. Times are
local to New Zealand (Pacific/Auckland).

Use `meta.payment` for payment and ticketing details. For WRE, report
`meta.lost_ticket` separately from the tariff and after-hours fee. Keep
refund conditions, processing fee and processing time together. A null
section means those details are unavailable.

Cite the airport, URL and retrieval time in UTC. Neither tariff gives an
effective date. Freshness is unknown. Report counts and any partial result,
including skipped or missing bands. Never extrapolate, calculate a stay,
infer availability or quote a private parking operator.

[Bay of Islands Airport](https://www.bayofislandsairport.co.nz/parking-transfers)
claims copyright. Its [parking conditions](https://www.bayofislandsairport.co.nz/carpark-tc)
refer to fees displayed on entry. No open licence found.
[Whangarei District Airport](https://whangareiairport.co.nz/car-parking)
and its suppliers reserve all rights in the [site terms](https://whangareiairport.co.nz/Terms).
Confirm permission for redistribution or commercial use. MIT covers the code.
See [source notes](references/source-notes.md).

Bay of Islands Airport’s robots.txt permits search, AI input and training.
