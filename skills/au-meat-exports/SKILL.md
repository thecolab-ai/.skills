---
name: au-meat-exports
description: "Look up Australia's latest monthly meat exports by destination area in kilograms, including lamb, mutton, goat, pork and chilled or total beef and veal. Covers DAFF’s in-month snapshot, excluding historical workbooks, export values and live animals."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Department of Agriculture, Fisheries and Forestry"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.agriculture.gov.au/export/controlled-goods/meat/statistics"
  thecolab.allowed_domains: "www.agriculture.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian meat exports

Read the latest area table from [DAFF red meat export statistics](https://www.agriculture.gov.au/export/controlled-goods/meat/statistics). Use this for the published month as of its update date. It may be a partial month. Historical and end-of-month workbooks are outside this lookup.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --area USA --product beef
python3 scripts/cli.py --area Japan --json
```

- Area is a case-insensitive substring. USA and Canada each have separate coast rows. Use Total Aus for the department's national row. A country within a group such as Other Asia has no separate figure here.
- Product choices are `chilled` (chilled beef/veal), `beef` (all beef/veal), `buffalo`, `mutton`, `lamb`, `goat`, `pork`, `fancy` (fancy meats) and `total`. Omit to see every column. Weights are kilograms.
- **Avoid double counting.** Chilled is included in beef. Total Aus already covers the destination rows. Report published totals even when individual weights do not add up exactly. DAFF flags a source system change on 6 July 2026 and possible differences from MLA.
- JSON returns `results` with area and `kg` by product. The `meta` object records column labels, month, source update date (`latest_data`), age warning over 14 days by Canberra date (Australia/Sydney), UTC retrieval time, source URL, attribution and row counts including the national row. One complete table is filtered locally.
- Exit 2 indicates unsupported input or no match, 3 missing time zone, 4 blocked or rate limited, 5 network failure, 6 changed or inconsistent data.

Credit the Commonwealth of Australia, Department of Agriculture, Fisheries and Forestry. [DAFF copyright](https://www.agriculture.gov.au/about/copyright) applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise stated. Logos and third-party material are excluded. Indicate changes such as filtering and renaming columns. See [source notes](references/source-notes.md).
