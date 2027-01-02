---
name: nz-discount-office
description: "Find Discount Office New Zealand supplies by keyword or SKU and read public NZD unit prices including and excluding GST at each listed quantity break. No member pricing, order totals or delivery quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Discount Office"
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
  thecolab.source_url: "https://discountoffice.co.nz/"
  thecolab.allowed_domains: "discountoffice.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Discount Office NZ

From this directory, look up [Discount Office](https://discountoffice.co.nz/)
supplies by product name, model or SKU.

```sh
python3 scripts/cli.py search TN2445 --json
python3 scripts/cli.py search 'TN–2445' --literal --json
python3 scripts/cli.py product brother-tn2445-tn-2445-black-compatible-toner
python3 scripts/cli.py product a4-80gsm-white-paper-envirocopy-x-5 --json
```

- Search returns up to five suggestions without a total or paging. It
  standardises typographic quotes and dashes and keeps SKU hyphens. Use
  `--literal` to send the original spelling and punctuation after trimming
  outer whitespace. This can change which products appear. Match the
  exact product and use its handle. For products with options, only the
  displayed default SKU is priced. Check it against the requested option.
  A model search may return genuine and
  compatible supplies. It does not confirm printer compatibility.
- Quote the title, SKU and NZD price for the listed product or pack. Use
  brand and GTIN-13 when published to distinguish similar items. Preserve
  each printed quantity range with its **unit** prices including and excluding
  GST. No calculations, membership discounts, availability or shipping costs.
  A null `quantity_breaks` means no table verified.
- Cite the source URL and UTC retrieval time. The store supplies no update
  timestamp. `price_valid_until` is the published offer metadata when
  supplied. Report expired offers as historical prices only. Report skipped
  suggestions or quantity ranges. Never extend a price over a skipped range.
- An empty suggestion list exits 0. Invalid searches exit 2, access refusals 4, network failures 5
  and missing or inconsistent listings 6.

© Adamco Limited. The [terms](https://discountoffice.co.nz/pages/terms-conditions)
state that prices include GST and may change without notice. The site also
shows a separate ex-GST column. No open licence identified. MIT covers the
code. See [source notes](references/source-notes.md).
