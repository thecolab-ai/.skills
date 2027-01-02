---
name: au-sea-swift
description: "Look up Sea Swift freight schedules in northern Australia for Torres Strait, Cape York, Tiwi and other island and remote communities. Returns published voyage and cargo dates, no tracking, year guesses or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld,nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Sea Swift"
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
  thecolab.source_url: "https://www.seaswift.com.au/schedules/"
  thecolab.allowed_domains: "www.seaswift.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sea Swift northern freight voyages

Look up [Queensland](https://www.seaswift.com.au/schedules/qld/receivals/) or [Northern Territory](https://www.seaswift.com.au/schedules/nt/receivals/) destination schedules. The default results are voyage tabs. Omit the case-insensitive destination fragment for all tab names and their schedules. Matching includes voyage subheadings and names in explicit island group lists. Return the whole matching tab and keep each voyage with its own group.

```bash
python3 skills/au-sea-swift/scripts/cli.py qld --json
python3 skills/au-sea-swift/scripts/cli.py qld --destination Weipa
python3 skills/au-sea-swift/scripts/cli.py nt --destination Tiwis --json
python3 skills/au-sea-swift/scripts/cli.py qld --destination "Cairns Depot" --json
python3 skills/au-sea-swift/scripts/cli.py nt --destination Darwin
```

Include the group, voyage label, receiving conditions, planned and updated fields together. A printed departure date can also say no service. Some updated fields describe freight collection. Null means no update supplied. Preserve TBA, closure and no-service text. Unlabelled values have no assigned meaning. Linked documents, external notices and shipment tracking are outside this lookup.

Use the city or full depot name for the separate Cairns or Darwin tab. Darwin collection hours are in `notes`. Cairns has four `depot_tables`. Keep the heading, hours and trans-shipment group with the cells. After destination and collection (linehaul only), the three receiving columns are freezer, chiller and dry. Preserve separate schedule notices and the closing notes. These tabs have no voyage rows.

Keep dates as printed in day/month order. Do not infer the year from a voyage number or the page timestamp. Some entries are incomplete, inconsistent or past. Regional time zones are Australia/Brisbane (Queensland, UTC+10) and Australia/Darwin (NT, UTC+9:30), neither with daylight saving. No time conversion. No booking or delivery confirmation.

`meta` contains the source, UTC retrieval time, page modification timestamp (`latest_data`), tab counts, returned voyage count and paging flag. Voyage rows have no verified update timestamp. If `partial` is true, report blank tabs and the count and names of skipped rows in the warning. Service there is unknown. A selection containing only blank tabs exits 6. See [source notes](references/source-notes.md).

© Sea Swift, all rights reserved as stated on the [site](https://www.seaswift.com.au/). No open reuse licence identified in the [policies](https://www.seaswift.com.au/sea-swift-policies/).
