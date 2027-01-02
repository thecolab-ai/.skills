---
name: au-business-names
description: "Search Australian registered business names by trading name keywords or ABN in ASIC's weekly Business Names Register extract. Returns names, published ABNs, name status and former state identifiers. Excludes company registration, ownership, dates and name availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Securities and Investments Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.gov.au/data/dataset/asic-business-names"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian business names

Use `scripts/cli.py` to search the [ASIC Business Names Register extract](https://data.gov.au/data/dataset/asic-business-names).
Choose the exact 11-digit ABN (spaces optional) or full-text keywords in the
registered business name. Name matches are candidates and may span ABNs.

```bash
python3 skills/au-business-names/scripts/cli.py --name "Everyday Gifting" --json
python3 skills/au-business-names/scripts/cli.py --abn '88 000 014 675' --limit 2
python3 skills/au-business-names/scripts/cli.py --abn 88000014675 --offset 46 --limit 2 --json
```

- Report the extract time alongside each business name and its published
  status. Former state and number relate to the previous registering authority.
  They do not indicate where a business operates today.
- Keep missing ABNs unknown. ASIC may suppress them or omit them for names
  linked to multiple ABNs. An unsuccessful lookup cannot establish that a name
  is available or an ABN has no names. See [ASIC Connect](https://connectonline.asic.gov.au/)
  for current information.
- Registration and cancellation dates are excluded because the searchable API
  can swap days and months. See [source notes](references/source-notes.md).
- `--json` returns `results` and `meta`. Give the matching row total and note
  partial pages. Keep the same query and `--limit` (1–50, default 10).
  Use `next_offset` as `--offset` until null. Confirm the extract timestamp
  stays the same across pages.

Credit the Australian Securities and Investments Commission under
[Creative Commons Attribution 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Link the dataset and licence, and identify filtering and renamed fields.
