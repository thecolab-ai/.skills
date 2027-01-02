---
name: act-listed-species
description: "Search Canberra, Australia ACT threatened and protected native species lists by common, Ngunnawal, scientific or listed name, taxon ID, group, subcategory, family or conservation status. Returns dated register entries and taxonomic notes, excluding sightings, federal listings and legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "ACT Office of Nature Conservation"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/yh5m-n9q2"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT listed species

Use the [Office of Nature Conservation's combined list](https://www.data.act.gov.au/d/yh5m-n9q2) for ACT conservation listings in Australia.

```bash
python3 skills/act-listed-species/scripts/cli.py --name "Gang-gang"
python3 skills/act-listed-species/scripts/cli.py --id 2145 --json
python3 skills/act-listed-species/scripts/cli.py --family Orchidaceae --list protected --json
python3 skills/act-listed-species/scripts/cli.py --subcategory Orchid --list threatened --json
python3 skills/act-listed-species/scripts/cli.py --group Bird --status Endangered --json
```

- Combine filters to narrow results. Use a case-insensitive fragment for common, Ngunnawal, scientific or listed name. Common and Ngunnawal names may be absent. Preserve the published spelling and include `meta.name_credit` when supplied. Use the exact numeric ACT taxon ID, group (e.g. Plant or Frog), subcategory, family, conservation status (e.g. Rare or Critically Endangered) or `--list threatened` or `--list protected`.
- Report the list and exact ACT category together. TNSL means Threatened Native Species List. PNSL means Protected Native Species List and includes restricted trade entries. Report listing dates as ACT calendar dates (Australia/Sydney) where given. Keep eligibility codes and notes verbatim.
- Preserve both scientific and listed names, rank and ID. One ID may appear under several names. A listing may cover several taxa. Counts refer to entries, never distinct species. A missing match leaves protection unknown.
- Give matched and total counts, source URL, UTC update and retrieval times, and the snapshot warning. JSON includes `paging_complete` and age in days. Updates are as needed. This snapshot cannot establish presence, current legal status, permission to trade or federal protection.
- When `meta.partial` is true, report `skipped_count` and the names in `skipped`. The total includes skipped entries. A search with no readable match on a partial snapshot exits 6.
- Empty lists succeed when counts agree. Exit 2 means invalid input or no match in a populated list, 4 or 5 access or network failure, 6 unverifiable data. See [source notes](references/source-notes.md).

© Australian Capital Territory, Office of Nature Conservation. The dataset credits Winanggaay Ngunnawal Language Aboriginal Corporation for Ngunnawal names. Data under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/). Field selection, list labels, date formatting and filtering added.

The ACT data portal’s robots.txt asks for one second between requests.
