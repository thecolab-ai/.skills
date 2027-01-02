---
name: au-smeg
description: "Find Smeg Australia appliance manuals and labelled specifications by exact model number, including product and packaged dimensions. Excludes stock, prices and installation advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Smeg Australia"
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
  thecolab.source_url: "https://www.smeg.com/au/products/"
  thecolab.allowed_domains: "www.smeg.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Smeg Australia manuals and appliance specifications

Look up an exact model from the [Australian model index](https://www.smeg.com/au/sitemap/products.xml). Keep the suffix. This reads a single public product page.

```bash
python3 skills/au-smeg/scripts/cli.py DWAU6224X4
python3 skills/au-smeg/scripts/cli.py FAB5RWH5AU
python3 skills/au-smeg/scripts/cli.py SFRA9300TN
python3 skills/au-smeg/scripts/cli.py KLF05RDAU --json
```

Use `meta.documents` for direct document references (label and link). Only links to the manufacturer's document service on the page are returned. This includes instructions and warranty documents where listed. No document is fetched. A null list means none identified, availability unknown.

Each result is a labelled text field with its section and original units. Keep the labels, especially for product, packaged, handle and door-open sizes. No inferred clearances, installation guidance, marketing icons or accessory recommendations. `meta.total` counts fields on this page. No pagination. Cite the source URL and UTC retrieval time. The listing has no verified effective date (`latest_data` is null).

Exit 2 for invalid or missing model, 4 for refusal or rate limits, 5 for network errors, 6 for unverifiable or changed pages.

The [Smeg legal page](https://www.smeg.com/au/legal) identifies Smeg S.p.A. and refers to its Code of Ethics. No open data licence or commercial reuse grant identified. Check permission for reuse.
See [source notes](references/source-notes.md).
