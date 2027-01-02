---
name: nsw-yellow-fever-clinics
description: "Find NSW Health’s listed yellow fever vaccination clinics in New South Wales, Australia, by suburb, postcode or practice name. Returns addresses and published phone numbers. No bookings, vaccine stock, access guarantees, travel requirements or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "health"
  thecolab.source_owner: "NSW Health"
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
  thecolab.source_url: "https://www.health.nsw.gov.au/immunisation/Pages/yellow-fever-clinics.aspx"
  thecolab.allowed_domains: "www.health.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW yellow fever vaccination clinics

Look up the [NSW Health clinic directory](https://www.health.nsw.gov.au/immunisation/Pages/yellow-fever-clinics.aspx)
from this folder. Some cloud servers receive HTTP 403. Run from a home
connection if blocked.

```bash
python3 scripts/cli.py --suburb Newcastle
python3 scripts/cli.py --postcode 2899 --json
python3 scripts/cli.py --name "Castle Towers" --postcode 2154
```

Omit filters for the full single-page table. Combine filters to narrow
results. Suburb and four-digit postcode are exact, practice name is a
substring. Suburbs allow Mt or Mount, a trailing comma and omission of a
parenthetical district. Practice searches accept “and” for “&”. Matching
ignores case, accents, quotes and dash styles. This matches the published fields
locally, with no distance ranking or address validation. Some postcodes
appear inconsistent with the suburb. Preserve repeated entries, which
may refer to the same site.

Give the practice, address, suburb, postcode, phone (null means unknown),
source URL, page date (NSW calendar) and UTC retrieval time. **Listing
does not confirm public access, current accreditation, appointments or
vaccine availability.** Some entries are on military bases.

Report returned rows out of total rows. When `meta.partial` is true, count
and identify skipped rows and treat missing matches as unknown. Exit 2
means invalid input or no match in a populated directory, 3 missing time zone data, 4 blocked,
5 unavailable and 6 unverifiable source.
The lookup rejects future dates and warns about pages over one year old.
See [source notes](references/source-notes.md) for directory coverage.

[NSW Health copyright](https://www.health.nsw.gov.au/pages/copyright.aspx)
states CC BY 4.0 for NSW Health material except marks, third-party and
specially licensed content. It also requests a permission form for uses
beyond personal, in-house or non-commercial purposes. Retain the attribution
and identify filtering or trimming, including for the test extracts.

© State of New South Wales NSW Ministry of Health. For current information go to www.health.nsw.gov.au.

NSW Health’s robots.txt excludes layout resources and an unrelated program page, leaving this directory path open.
