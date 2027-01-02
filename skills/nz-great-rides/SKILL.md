---
name: nz-great-rides
description: "Look up New Zealand's 23 Great Rides by trail name or region. Get cycling distance in kilometres, published riding time, headline grade and percentages by difficulty from Ngā Haerenga. No section conditions, closures or itinerary advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Ngā Haerenga New Zealand Cycle Trails"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.nzcycletrail.com/find-your-ride/23-great-rides"
  thecolab.allowed_domains: "www.nzcycletrail.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand Great Rides

Read [Ngā Haerenga's directory](https://www.nzcycletrail.com/find-your-ride/23-great-rides)
for published distances, durations and the mix of grades across each ride.

```bash
python3 scripts/cli.py --trail "Queen Charlotte"
python3 scripts/cli.py --region Waikato --json
python3 scripts/cli.py --trail "Alps 2 Ocean" --json
```

Both optional filters match part of the displayed name or location, ignoring
case, macrons, apostrophes, dash variants and spaces around slashes.
“Alps to Ocean” also matches Alps 2 Ocean. Combined filters must both match.
Omit them for all 23 rides. Locations can span regions. The directory uses
its own labels such as Eastland.

Report the headline together with the grade percentages. The label alone
doesn't describe every section. Retain the source's time range and units.
Include the card’s experience highlights and any printed TRAIL ALERT label.
A missing alert label says nothing about conditions. Check `meta.skipped` and
`meta.warning` for unreadable cards before describing coverage.
These are whole-ride listings without an update date. Use the linked ride
pages and local operators for section details and closures. Never infer that
a ride is open or suited to a particular rider.

© Ngā Haerenga New Zealand Cycle Trails. The [privacy statement](https://www.nzcycletrail.com/privacy-statement)
covers website data collection. No open licence or commercial reuse grant
was identified. Credit the source and check permission before reuse.
See [source notes](references/source-notes.md).
