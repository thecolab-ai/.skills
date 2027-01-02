---
name: dunedin-train-fares
description: "Look up Dunedin Railways scenic train fares in Otago, New Zealand. Compare Taieri Gorge and standard Seasider ticket prices in NZD, including family, infant, child, one-way and Dunedin local rates where listed. No bookings, eligibility checks or seat availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "transport"
  thecolab.source_owner: "Dunedin Railways Limited"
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
  thecolab.source_url: "https://dunedinrailwaystation.co.nz/plan-your-visit/fares-and-tickets/"
  thecolab.allowed_domains: "dunedinrailwaystation.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin Train Fares

Use `scripts/cli.py` only for bounded public read-only pages. Do not add account,
cart, checkout, booking, or payment flows. Read `references/source-notes.md` and
verify parsers with fixtures before running `scripts/smoke_test.py`.

Return data with the provenance envelope from `scripts/provenance.py`: source
URL, publisher, retrieval time, known data licence and source-stated latest data.
See `references/source-notes.md` for errors and optional spatial output.
From this directory, omit filters to list both trains. Use `--train`
with `taieri` or `seasider`, and `--group` with `standard` or `local`.

```sh
python3 scripts/cli.py --train taieri
python3 scripts/cli.py --train seasider --group local --json
```

Quote NZD per listed ticket with its age or family label. Keep FREE as
published (`price_label` is FREE and `price_nzd` is null). Numeric prices
are decimal strings. The [summary](https://dunedinrailwaystation.co.nz/plan-your-visit/fares-and-tickets/)
lists Taieri Gorge to Pukerangi including separate one-way prices and
standard Seasider to Merton and return. Excludes extended Seasider trips,
seasonal departures, packages and special events. No seat checks or totals.

Include the local condition. The summary mentions Otago generally but
specifies the Dunedin City Council area and proof in its local section.
The [locals page](https://dunedinrailwaystation.co.nz/locals/) mentions
both ratepayers and residents. Leave eligibility to the operator.
Effective dates are unknown. Retrieval is UTC.

Dunedin Railway Station reserves all rights. No open licence identified.
The [ticket terms](https://dunedinrailwaystation.co.nz/terms-and-conditions/)
state NZD, a booking fee and restrictions on personal commercial gain
from the service without prior written consent. See [source notes](references/source-notes.md).
