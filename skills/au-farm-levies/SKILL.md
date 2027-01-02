---
name: au-farm-levies
description: "Look up Australian agricultural levies and export charges for products such as wheat, wool, cattle, milk or wine. Read DAFF’s full published rates, units, bands and activity breakdowns. No calculation, liability or exemption decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Department of Agriculture, Fisheries and Forestry"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.agriculture.gov.au/agriculture-land/farm-food-drought/levies/rates/all-rates-tables"
  thecolab.allowed_domains: "www.agriculture.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian farm levies and export charges

Use the full Word breakdown linked from [DAFF’s rates tables](https://www.agriculture.gov.au/agriculture-land/farm-food-drought/levies/rates/all-rates-tables).
Run from this skill’s directory.

```bash
python3 scripts/cli.py --search "wheat levy"
python3 scripts/cli.py --search chestnut --json
python3 scripts/cli.py --search "plantation logs" --json
```

Search a phrase in the group, product or levy/export charge type. Multiple
words also match word beginnings in any order across those fields. For example,
“cattle export” includes exporter and owner charges. In word searches,
numbers match whole amounts, so “wine grapes 3000 tonnes” finds bands
mentioning 3,000. Case, accents, dashes and quotes are ignored.
Omit the filter for the full document. No match is an error.
Report any skipped rows and use the counts of verified rates.

- Keep each product, type and rate together. Quote all matching date ranges,
  sale conditions and thresholds. One product can appear in different
  transactions. This lookup cannot select an applicable rate, calculate
  liability or determine an exemption.
- Preserve the rate basis and units, including Australian dollars and cents,
  percentages, square metres and cubic metres. The component headings vary
  by group. Keep “nil” distinct from “n/a” (not applicable).
- Include the document modification time, retrieval time (both UTC), source
  and matched and total counts. The modification date does not establish
  when a charge takes effect. Current legal effect is unknown.

Credit the Australian Government Department of Agriculture, Fisheries and
Forestry. Under [DAFF copyright](https://www.agriculture.gov.au/about/copyright)
the material is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless
otherwise specified. The Commonwealth Coat of Arms, department logo and
separately licensed or restricted third-party material are excluded.
The CLI filters and reformats published tables. See [source notes](references/source-notes.md).
