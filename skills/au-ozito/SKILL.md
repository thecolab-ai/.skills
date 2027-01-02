---
name: au-ozito
description: "Look up Australian Ozito tool, kit and accessory specifications, warranty labels and manual sections by model code, including battery count and listed compatible models when published. No stock, prices or inferred compatibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Einhell Australia Pty Ltd"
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
  thecolab.source_url: "https://www.ozito.com.au/sitemap.xml"
  thecolab.allowed_domains: "www.ozito.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ozito Australia

For non-commercial lookups. Supply the model code including hyphens.
Spaces and other dash styles also work. Quotes and accents are ignored.
Use --list to find codes by prefix (at least two characters). The list
uses product URL names only. Check the exact model before quoting details.

```bash
python3 skills/au-ozito/scripts/cli.py PXLM --list
python3 skills/au-ozito/scripts/cli.py PXDDK-250C
python3 skills/au-ozito/scripts/cli.py PXLMB-370 --json
```

The index and its product sitemap are read once per call. An exact lookup
also reads one product. There is no paging. Totals cover matching model
URLs or rows of Technical details, as applicable. Preserve source labels,
units and warnings. Keep repeated labels in source order.
Report any skipped sitemap entries, technical rows or downloads using
`meta.skipped_count` and `meta.skipped`. Matches are unknown if a search
cannot find a model in an incompletely parsed index.
On PXLMB-370 the product name gave 37mm but the Length
field gave 370mm. Show both and leave actual length unknown. A Suits model
field is a supplier listing only. Never infer additional compatible tools.

JSON meta includes source URL and retrieval time in UTC. Sitemap modification
dates retain their source offsets and can be site-wide. Specification dates
are unknown. When present, downloads_url points to the manufacturer's
download section, with the original document labels in download_labels.
`warranty_labels` contains only explicit Warranty Information bullets.
Preserve separate tool, battery and charger wording. A null means unknown. No PDFs are downloaded or verified.

Exit 2 invalid or unknown code or missing product page, 4 blocked,
5 network failure or missing sitemap, 6 changed or
unsupported index or listing, including models without a technical table.

© Einhell Australia Pty Ltd. The [imprint](https://www.ozito.com.au/imprint/)
reserves all rights and prohibits copying, dissemination, alteration and
making site content accessible to third parties for commercial purposes.
See [source notes](references/source-notes.md).
