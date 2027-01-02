---
name: adelaide-central-market
description: "Find Adelaide Central Market traders in South Australia by name or food category and look up a stall number or location and weekly stall hours. Excludes holiday overrides, live opening status and inventory."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Adelaide Central Market Authority"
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
  thecolab.source_url: "https://adelaidecentralmarket.com.au/trader-directory/"
  thecolab.allowed_domains: "adelaidecentralmarket.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Central Market

Use `scripts/cli.py` to search the [public trader directory](https://adelaidecentralmarket.com.au/trader-directory/). Choose the slug in a result for a single stall lookup.

```bash
python3 scripts/cli.py --category seafood --json
python3 scripts/cli.py --name cheese
python3 scripts/cli.py --trader big-table --json
python3 scripts/cli.py --trader angelakis
```

- With no filter the CLI returns the full embedded search index, including traders beyond the first visible page. Name and category are case-insensitive substrings. Straight and curly apostrophes match. The category “Meat, Poultry & Seafood” includes non-seafood sellers. A category match does not establish stock or products.
- Use one filter at a time. `--trader` takes an exact slug and adds the stall identifier and all seven days of regular **stall** hours, in Australia/Adelaide local time (ACST or ACDT). The identifier can be a location such as Southern Roadway. A missing stall label yields `stall: null` (unknown). Keep the wording as published. Live opening and holiday exceptions are unknown.
- Cite the result link, `meta.latest_data` (page modification time) and UTC retrieval time. The page timestamp does not date individual hours. The directory can omit expansion traders and temporary stalls. A missing match or changed page yields an error.

The [directory](https://adelaidecentralmarket.com.au/trader-directory/) links a [privacy policy](https://adelaidecentralmarket.com.au/wp-content/uploads/2026/10/ACMA-Privacy-Policy-.pdf). No data reuse licence or commercial-use grant was identified. Check permission before republication. See [source notes](references/source-notes.md).
