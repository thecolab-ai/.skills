---
name: nt-vehicle-inspectors
description: "Search the Northern Territory, Australia authorised vehicle inspector directory by area, vehicle category or business. Returns published names, locations and phones. Listing currency unknown, excludes the separate mobile list and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nt.gov.au/driving/rego/vehicle-inspections/authorised-vehicle-inspectors"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory vehicle inspection directory

From the skill folder, read the NT Government's area tables.

```bash
python3 scripts/cli.py --area Katherine --category C
python3 scripts/cli.py --area 'Palmerston/Yarrawonga' --category B --json
python3 scripts/cli.py --search Braitling --json
```

Area selects a table. Either name in a combined heading selects the whole
table. For example, `--area Nightcliff` also covers Coconut Grove. Quote the
full heading and check each address before identifying a suburb.
`--search` matches part of a business name or location and ignores periods.
Both filters ignore case, accents, quotes and extra spaces and treat dashes
as spaces. Filters combine. Without filters all
rows are returned. Counts are directory entries, not distinct inspectors.

Category matches a listed letter only. A covers light vehicles, B motorcycles,
C heavy vehicles, D plant and equipment, E commercial passenger vehicles,
F light trailers, G all trailers and V vintage, veteran and classic cars.
Keep the source wording and weight limits in `meta.categories`. F and G
are separate codes. Do not infer one from the other.

**Current authorisation is unknown.** Quote the area, business, address,
phone, exact category list, source link and freshness warning. The page
modification date can be years old. It gives no individual listing dates.
Keep the NT page generation time (ACST) separate from UTC retrieval.
The page distinguishes compliance checks and links a separate list of mobile
inspectors. This lookup covers neither. No bookings or eligibility decisions.

[NT Government copyright](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restricts reproduction and reuse to fair dealing for private study, research,
criticism or review, or express Creative Commons terms. No CC licence was
identified for this directory. See [source notes](references/source-notes.md).

Missing or unreadable phones stay null. Warnings name incomplete and skipped listings, including invalid vehicle categories. Report the skipped count from `meta.skipped` when present.
