---
name: tas-park-stays
description: "Find campgrounds, cabins, huts and other park accommodation in Tasmania, Australia by park or stay name. Read published site types, fees and booking conditions from the stay information panel. No availability, reservations or live access."
license: MIT
compatibility: "Requires Python 3.10+ with Australia/Hobart timezone data and network access"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Tasmania Parks and Wildlife Service"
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
  thecolab.source_url: "https://parks.tas.gov.au/where-to-stay"
  thecolab.allowed_domains: "parks.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmanian park camping and accommodation

Run from the skill folder. No query lists the entire [Where to stay directory](https://parks.tas.gov.au/where-to-stay).
Match part of a park or accommodation name ignoring case. With --details,
give an exact stay name or a unique match to fetch one information panel.

~~~bash
python3 scripts/cli.py "Maria Island" --json
python3 scripts/cli.py Waldheim --details
~~~

Give the stay, park, direct link, page modification time and UTC retrieval
time. Page times are assumed local to Tasmania (Australia/Hobart, AEST or
AEDT). Include the counts and identify skipped listings on partial results.
Each count refers to directory pages for accommodation, not individual
pitches. All cards sharing a stay link are skipped. The directory is unpaged.

For a detail lookup keep the printed site types, park pass note, AUD fees
with their units, and booking conditions together. Preserve table rows,
exceptions and maximum stay wording. A missing field is unknown. A single
page can cover several camping areas. The panel may omit conditions in
the body, alerts or linked documents. Page dates do not confirm current
prices, availability or access. No booking system is queried.
The CLI rejects panels with recognised hidden or struck-through terms.
It does not load external stylesheets.

No match, ambiguity or invalid input exits 2, missing Australia/Hobart
timezone data (tzdata) 3, blocked access 4, network
failure 5, and unverifiable or inconclusive results 6.

© State of Tasmania. Under the [copyright and disclaimer](https://www.tas.gov.au/stds/codi.htm),
use is non-commercial only unless otherwise indicated. Acknowledge the
owner and source location when quoting or reproducing information.
Other uses require permission. See [source notes](references/source-notes.md).

Tasmania Parks’ robots.txt excludes Meta-ExternalAgent and disallows crawling /search.
