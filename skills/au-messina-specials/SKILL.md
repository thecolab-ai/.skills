---
name: au-messina-specials
description: "List Gelato Messina Australia’s monthly gelato specials with published rotation dates, flavour components, counter restrictions and product links. Excludes store stock, prices and allergy advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Gelato Messina"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://specials.gelatomessina.com/current-specials"
  thecolab.allowed_domains: "specials.gelatomessina.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gelato Messina monthly specials

Read the full [Australian rotation](https://specials.gelatomessina.com/current-specials)
from this skill directory. One public request covers every card.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Give the published rotation dates, source link and UTC retrieval time.
  The page gives calendar dates without a changeover time or zone.
  The freshness check uses Sydney local dates (AEST or AEDT).
- Report the flavour name, components, link and any counter or delivery
  notes. A false `made_to_order_label` means the badge was absent.
  Individual launch dates and cabinet stock are unknown. Flavours may sell out.
  Components are a menu summary. Never infer allergens or dietary suitability.
- Include `returned` of `total`. When `partial` is true, report `skipped_count`
  and the names, positions and reasons in `skipped`. There is no pagination.
  This skill excludes the permanent menu, prices, voting and ordering.

© Gelato Messina. No open licence or separate reuse terms found on the
[specials site](https://specials.gelatomessina.com/). Link to the listings.
See [source notes](references/source-notes.md) for date checks and errors.
JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline
and `scripts/smoke_test.py` for one live check.
