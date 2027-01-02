---
name: au-westinghouse
description: "Look up Westinghouse Australia kitchen and laundry appliance dimensions by model code, including total width, depth and height in mm and published cabinet or capacity figures. Personal use only. No fit advice, prices or stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Westinghouse Australia"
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
  thecolab.source_url: "https://www.westinghouse.com.au/"
  thecolab.allowed_domains: "www.westinghouse.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Westinghouse Australia dimensions

Use an exact model code, including any suffix. Quotation marks, macrons
and typographic dashes in pasted codes are normalised. To find candidates, use
--list with the beginning of a code. Covers ovens, cooktops, rangehoods,
microwaves, fridges, freezers, dishwashers, washers, dryers and combos
with model links in the [Australian sitemap](https://www.westinghouse.com.au/sitemap.xml).
Excludes support-only listings and accessories.

```bash
python3 skills/au-westinghouse/scripts/cli.py WBE5300 --list
python3 skills/au-westinghouse/scripts/cli.py WBE5300SC-R
python3 skills/au-westinghouse/scripts/cli.py WHE6351SA
python3 skills/au-westinghouse/scripts/cli.py WSF6602WC --json
python3 skills/au-westinghouse/scripts/cli.py WWF1044M7SA
```

Return the labels and values from Dimensions. Distinguish total and cabinet
measurements in mm, and total and gross capacity in litres. Preserve units,
standards and qualifiers. `meta.capacity_rows` separately lists Main oven
gross and useable litres and Product profile capacity or place settings
when shown. Keep the section and label. Never infer an unstated unit.
These rows alone cannot establish installation
clearances, fit or availability. No advice, prices or stock checks.

JSON results contain matching links or dimension rows. Meta gives the source,
UTC retrieval time, indexed model count and total returned. Report
`skipped_count` and `skipped` whenever `partial` is true. One sitemap and
at most one model page, no paging. Sitemap modification dates include UTC
offsets. They do not date the specifications or confirm ongoing production.
Exit 2 invalid or unknown code, 4 blocked, 5 network error, 6 changed,
incomplete or conflicting data.

[Electrolux terms](https://www.westinghouse.com.au/support/terms-and-conditions/)
allow viewing and downloads for personal, non-commercial use only. Retain all
notices. No public or commercial reuse. Transfer requires notice and recipient
agreement to the terms. ™ Westinghouse Electric Corporation © 2026 Electrolux
Home Products Pty. Ltd. All Rights Reserved.
See [source notes](references/source-notes.md).
