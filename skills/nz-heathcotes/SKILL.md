---
name: nz-heathcotes
description: "Read a Heathcotes New Zealand appliance or electronics product URL for the model, NZD price, availability message and specifications such as dimensions, energy and water usage. Single-variant pages only. Excludes search and branch stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Heathcote Appliances Limited"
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
  thecolab.source_url: "https://www.heathcotes.co.nz/"
  thecolab.allowed_domains: "www.heathcotes.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Heathcotes NZ product lookup

Use Python 3.10+ from the skill folder. This site sometimes refuses cloud
servers with a challenge page. Run it from a home connection if blocked.

```bash
python3 scripts/cli.py bosch-8kg-series-4-front-load-washing-machine-white-wan28288au
python3 scripts/cli.py https://www.heathcotes.co.nz/bosch-10kg-series-6-front-load-washing-machine-white-wgg254z1au --json
```

Supply one direct product URL without tracking parameters or its hyphenated
slug. The selected colour must have a single variant, a matching structured
offer, availability details and a specification table. A missing or
inconsistent product returns an error.

- Report the model and NZD price alongside the availability label and
  shipping qualification. These are online listings. They cannot establish
  branch inventory, pickup, final cost or delivery dates.
- Preserve the source's labels and units. Keep packaged dimensions separate
  from appliance dimensions and per-cycle usage separate from annual figures.
  Omitted specifications are unknown.
- Include the product URL, UTC retrieval time and any offer expiry (checked
  against the Pacific/Auckland calendar date). Pages have no update timestamp.

[Heathcotes terms, sections 2–4](https://www.heathcotes.co.nz/terms-and-conditions)
allow corrections to pricing, specifications and availability and give no
guarantee of accuracy or supply. No open licence was identified.

See `references/source-notes.md` and `scripts/provenance.py` for details.
`scripts/test_contract.py` runs offline and `scripts/smoke_test.py` checks a
fixture and one live listing.
