---
name: nz-shoe-clinic
description: "Find running shoes at Shoe Clinic New Zealand and check exact size labels, published width tags, NZD prices and online availability. Suggestions only for search. Excludes size conversions, fitting advice and in-store stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Shoe Clinic Franchises Limited"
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
  thecolab.source_url: "https://www.shoeclinic.co.nz/"
  thecolab.allowed_domains: "www.shoeclinic.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Shoe Clinic NZ sizes and prices

**© Shoe Clinic.** Keep this acknowledgement and all source notices with
answers. The [site terms](https://www.shoeclinic.co.nz/policies/terms-of-service)
allow personal, non-commercial use or research with acknowledgement.
Redistribution or commercial use requires express permission.

From this skill folder use Python 3.10+ and public internet access.

```bash
python3 scripts/cli.py search gel-kayano --json
python3 scripts/cli.py product asics-w-gel-kayano-33-women-oatmeal-cream --json
python3 scripts/cli.py product asics-male-gel-kayano-33-black-black-a1b1ms622ka-blackbla --size 7.5USM
```

- Search yields up to five suggestions, with no total or source date.
  Suggestions can include related products. A product-level availability
  flag says nothing about a specific size. Use the handle for the exact
  model and colour. Only products with a single Size selector are supported.
- Omit `--size` to see every listed label. The filter ignores case and
  requires the full printed label, including any suffix. Preserve literal
  sizes and widths. Do not convert between systems or infer missing widths.
  An unlisted size returns an error. A sold-out size still has a listed
  price and returns `available_online: false`.
- Include the online NZD price, availability, variant URL, update timestamps
  with original offsets and UTC retrieval times. Report returned versus total
  sizes. Neither stock quantities nor branch availability are supplied.

See `references/source-notes.md` and `scripts/provenance.py` for details.
`scripts/test_contract.py` runs offline and `scripts/smoke_test.py` checks
a fixture and one live suggestion and product lookup.
