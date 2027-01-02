---
name: geelong-pool-prices
description: "Check City of Greater Geelong, Victoria, Australia pool entry prices for Leisurelink, Splashdown, Norlane ARC, BASC, Kardinia or Lara. Find casual swim, concession, multi-visit, slide, fitness and training prices with expiry date. No membership rates, bookings or opening times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "geelong"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "City of Greater Geelong"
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
  thecolab.source_url: "https://app.geelongcity.vic.gov.au/leisurelink/visit/prices/article/item/8d49c6d6a254589.aspx"
  thecolab.allowed_domains: "app.geelongcity.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Greater Geelong aquatic centre prices

Look up one council entry table per call. This site refused connections
from Europe and New Zealand at verification. Run from an Australian connection.

```sh
python3 scripts/cli.py leisurelink --json
python3 scripts/cli.py lara
python3 scripts/cli.py kardinia --json
```

| Centre argument | Price table |
| --- | --- |
| leisurelink | [Leisurelink](https://app.geelongcity.vic.gov.au/leisurelink/visit/prices/article/item/8d49c6d6a254589.aspx) |
| lara | [Lara Swimming Pool](https://app.geelongcity.vic.gov.au/larapool/visit/prices/article/item/8d49dd74d1b3533.aspx) |
| basc | [BASC](https://app.geelongcity.vic.gov.au/basc/visit/prices/article/item/8d49d3c998a8ed8.aspx) |
| splashdown | [Splashdown](https://app.geelongcity.vic.gov.au/splashdown/visit/prices/article/item/8d49d2a0101784d.aspx) |
| norlane | [Norlane ARC](https://app.geelongcity.vic.gov.au/norlanearc/visit/prices/article/item/8d49d3711a96ac7.aspx) |
| kardinia | [Kardinia Aquatic Centre](https://app.geelongcity.vic.gov.au/kardiniaaquatic/visit/prices/article/item/8d49dd63ad3eab0.aspx) |

Use `--json` with any centre. Quote the full section and item together.
Preserve age bands, concession notice, pack size, member conditions, season
and included entry. Prices in AUD are as listed. Do not divide pack prices
or infer missing prices. Report the council URL, last update, expiry
(Melbourne local dates) and UTC retrieval time. A price does not confirm
the pool, class or slide is operating.

[City of Greater Geelong terms](https://www.geelongcity.vic.gov.au/council/council-and-organisation/using-website/terms-and-conditions)
restrict use to personal or internal purposes. Users must be at least 18
and able to contract in Australia. No commercial use, modification or
third-party distribution. Retain proprietary notices. Copyright belongs to
the council or relevant owner. See [source notes](references/source-notes.md).
