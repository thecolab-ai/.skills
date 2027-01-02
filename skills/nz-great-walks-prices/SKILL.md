---
name: nz-great-walks-prices
description: "Look up New Zealand DOC Great Walks hut and campsite fees by track, season, child age and NZ resident or international visitor, including named hut prices and exceptions. No totals, availability, eligibility or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Department of Conservation (NZ)"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.doc.govt.nz/parks-and-recreation/things-to-do/walking-and-tramping/great-walks/"
  thecolab.allowed_domains: "www.doc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# DOC Great Walks fees

Read the **individual track page** linked from [DOC Great Walks](https://www.doc.govt.nz/parks-and-recreation/things-to-do/walking-and-tramping/great-walks/)
with Python 3.10+ from the repository root.

```bash
python3 skills/nz-great-walks-prices/scripts/cli.py milford
python3 skills/nz-great-walks-prices/scripts/cli.py whanganui --json
```

Choose `abel`, `heaphy`, `kepler`, `waikaremoana`, `milford`, `paparoa`,
`rakiura`, `routeburn`, `tongariro` or `whanganui`. No Hump Ridge, track
alerts, availability, discounts, pass rules, eligibility decisions or bookings.
Use doc-nz for booking spaces.

Return the named facility, exact date range and age column with the fee
in NZD per person per night. NZ and INT are the visitor categories on
the page. A booking season is context only. The fee table has no effective
year or reliable edit date. Include the track link and UTC retrieval time.

Keep the warning. DOC's [general pricing tables](https://www.doc.govt.nz/about-us/our-role/managing-conservation/recreation-management/great-walks-management/pricing/)
can disagree with these pages about October dates and Lake Waikaremoana
child fees. Report those uncertainties. Avoid claiming a date-specific quote.
See [source notes](references/source-notes.md).

Source: Department of Conservation (NZ). Crown copyright.
[DOC reuse terms](https://www.doc.govt.nz/footer-links/copyright/) allow reuse
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions
including third-party material, other licences, emblems and design.
Credit DOC in text, link to the page and note that the tables are reformatted.
