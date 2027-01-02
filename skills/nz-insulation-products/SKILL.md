---
name: nz-insulation-products
description: "Look up insulation in the New Zealand Energy Efficiency and Conservation Authority’s List of Accepted Insulation Products. Find ceiling, underfloor or wall products by brand, manufacturer, material or GMS name, with R-values, climate zone headings and Yes, No or Lower Spec flags. Does not determine Warmer Kiwi Homes grant eligibility, Building Code compliance or product suitability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Energy Efficiency and Conservation Authority (EECA)"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.eeca.govt.nz/co-funding-and-support/products/warmer-kiwi-homes-programme/products-approved-for-funding/"
  thecolab.allowed_domains: "www.eeca.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# EECA insulation products

Look up the New Zealand [List of Accepted Insulation Products](https://www.eeca.govt.nz/co-funding-and-support/products/warmer-kiwi-homes-programme/products-approved-for-funding/). EECA publishes this workbook for Warmer Kiwi Homes and council programmes.

```bash
python3 skills/nz-insulation-products/scripts/cli.py ceiling --search GreenStuf --json
python3 skills/nz-insulation-products/scripts/cli.py underfloor --json
python3 skills/nz-insulation-products/scripts/cli.py wall --search Mammoth --json
```

- Omit `--json` for text. Each response covers a whole worksheet or all case-insensitive substring matches in manufacturer/importer, brand, product type, material or GMS name. No pagination. A missing match gives an error.
- Report product name, worksheet, R-value (m²·K/W), each complete climate zone heading and saved flag, and any comments. Preserve **No**. For **Lower Spec**, always include EECA's qualification in `meta.lower_spec`.
- Never infer grant eligibility, suitability or Building Code compliance. [Warmer Kiwi Homes rules](https://www.eeca.govt.nz/co-funding-and-support/products/warmer-kiwi-homes-programme/information/) exclude wall insulation even though the workbook has a Wall sheet.
- Cite the workbook URL, `meta.latest_data` (the “from” month on Instructions), filename date and UTC retrieval time. The list has no guaranteed update interval. Its current validity is unknown.
- The [EECA site](https://www.eeca.govt.nz/co-funding-and-support/products/warmer-kiwi-homes-programme/products-approved-for-funding/) states all rights reserved. No open licence is assumed. Attribute EECA and check permissions for reuse.

See [source notes](references/source-notes.md) for parsing details and offline checks.
