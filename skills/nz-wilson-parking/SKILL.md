---
name: nz-wilson-parking
description: "Search Wilson Parking New Zealand car park links by town or street and look up a site's published rates by payment method, early bird conditions and access hours. No quotes, bookings or vacancies."
license: MIT
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Wilson Parking New Zealand"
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
  thecolab.source_url: "https://www.wilsonparking.co.nz/sitemap.xml"
  thecolab.allowed_domains: "www.wilsonparking.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wilson Parking NZ

Run from the skill folder with Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py search "gloucester street" --json
python3 scripts/cli.py rates christchurch/christchurch-cbd/160-gloucester-street-
python3 scripts/cli.py rates auckland/auckland-cbd/downtown-car-park --json
python3 scripts/cli.py rates wellington/wellington-cbd/99-The-Terrace --json
```

Search checks every three-part location URL in the [sitemap](https://www.wilsonparking.co.nz/sitemap.xml)
for all words as case-insensitive substrings. Use URL spellings. Matches only
show links. They may omit an address, include old pages or lead to quote-only
sites. Copy a key exactly, including capital letters and trailing hyphens.
Page modification times describe the linked pages. They do not date the
tariffs. When a matching timestamp is missing or unreadable, search keeps
the link, sets `page_modified` to null and marks `meta.partial` true.

Give the site address, NZD price for each payment method, band, conditions,
park details and hours (Pacific/Auckland) together. Distinguish the “from”
summary from the grid. A quote link has no published price. Include the
source and UTC retrieval time. Rates have no published effective date.
No live access or vacancy checks, total calculations, payment or booking.
A band labelled FREE keeps its label and reports blank prices as JSON null.
Keep day labels as published. For rates, when `meta.partial` is true, report the days in
`meta.missing_days` as unknown, even if a similar label appears.
Report any `meta.skipped_products` with their reasons. Malformed hours or
no verifiable tariff grid return errors. A missing car park page (HTTP 404)
returns invalid input. Search again for a current key.

© Wilson Parking. The [disclaimer](https://www.wilsonparking.co.nz/legal-information/disclaimer/)
does not warrant completeness or accuracy. Charges and conditions can
change without notice and are displayed at entrances. See the [parking terms](https://www.wilsonparking.co.nz/legal-information/terms-conditions2/).
All rights reserved. No open licence stated. Check permission before reuse.
See [source notes](references/source-notes.md).
