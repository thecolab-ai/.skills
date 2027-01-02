---
name: nz-lighting-direct
description: "Check Lighting Direct New Zealand showroom stock by product handle and location. Returns stock labels and whether the showroom supports online Click & Collect. No quantities, orders or pickup promises."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Lighting Direct Limited"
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
  thecolab.source_url: "https://lightingdirect.co.nz/"
  thecolab.allowed_domains: "lightingdirect.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Lighting Direct NZ showroom stock

Use a handle from [Lighting Direct NZ](https://lightingdirect.co.nz/).
Copy the part after `/products/` without any query string. Run from here.

```bash
python3 scripts/cli.py florian-12-light-pendant-antique-brass --store Hastings
python3 scripts/cli.py alfred-1-light-pendant-antique-nickel --store "East Tamaki" --json
```

- This reads the selected variant on the plain product page. Check its
  title, SKU if given and variant ID against the requested finish or size.
  Do not apply stock to another variation.
- Omit `--store` for all listed showrooms or supply part of a name, a city
  such as Auckland or a four-digit postcode. A city can match several branches.
  Quote the showroom, address and the stock label. Report Click & Collect
  support separately. A participating showroom can list an item as out of
  stock. A showroom can have stock without offering online collection.
- Report a product's in-store collection restriction when `meta.collect_only`
  is true. Null means unverified. False does not confirm delivery to an address.
- Report the source URL for provenance, UTC retrieval time, returned and
  total counts and any skipped cards. One request covers one page. Stock
  update times, quantities, pickup readiness and delivery dates are unknown.
- Invalid input, a product page returning HTTP 404 or an unknown store exits 2.
  Access limits exit 4, connection
  problems 5 and unverifiable data 6. A failed lookup gives no stock signal.

© Lighting Direct Limited. The [terms](https://lightingdirect.co.nz/pages/terms-and-conditions)
limit document use to informational, personal or non-commercial purposes.
Retain all proprietary notices. Other uses require written permission.
The site requests external links to its homepage as internal paths can
change. MIT covers the code only. See [source notes](references/source-notes.md).

A blank showroom group makes the result partial with an unknown total. Name that group and report the verified rows. If no showroom can be verified for the request, the command exits 6.
