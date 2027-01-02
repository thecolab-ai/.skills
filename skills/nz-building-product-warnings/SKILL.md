---
name: nz-building-product-warnings
description: "List the formal building product warnings and bans that New Zealand MBIE publishes under the Building Act. Get scope, reasons, Building Code clause, start date, notice reference and PDF for issues such as foil insulation and loop bar details. Excludes product recalls, general safety alerts and compliance advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.source_url: "https://www.building.govt.nz/building-code-compliance/warnings-and-bans-on-building-products"
  thecolab.allowed_domains: "www.building.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ building product warnings and bans

Retrieve the notices listed in [MBIE's current warnings and bans section](https://www.building.govt.nz/building-code-compliance/warnings-and-bans-on-building-products) under the Building Act.

```bash
python3 skills/nz-building-product-warnings/scripts/cli.py --json
```

- Omit `--json` for text. The command checks each detail page. It returns all listed notices in source order without pagination or fails the whole lookup. It links to the notice PDFs without extracting them.
- Give the **kind**, reference, detailed scope, reason, Building Code clause, start date and both links. Keep restrictions in `scope` even if absent from the shorter index summary. A warning and a ban have different effects.
- Report `meta.latest_data` as the index update date. Each entry has its own `page_updated` and `effective_from`. These are NZ calendar dates. Retrieval times are UTC. The index may lag changes.
- This covers only the formal list. Exclude adjacent updates such as the separate fire door response. Never infer safety or compliance from presence or absence. Refer to the linked notices for full terms.
- Attribute the Ministry of Business, Innovation and Employment. [MBIE's copyright notice](https://www.building.govt.nz/about-building-performance/copyright) licenses Crown material under CC BY 4.0 unless otherwise stated. Logos, emblems, trademarks, site design and imagery are excluded.

See [source notes](references/source-notes.md) for parsing and checks.
