---
name: gisborne-impounded-dogs
description: "Look for a missing dog on Gisborne District Council’s public impounded dog register in New Zealand. Search by breed, colour, sex or impound ID for intake times and descriptions. Excludes ownership, microchips, release status and adoption enquiries."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "gisborne"
  thecolab.place: "gisborne"
  thecolab.category: "government"
  thecolab.source_owner: "Gisborne District Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://onlineservices.gdc.govt.nz/general-content/service?serviceName=ImpoundedDogsList&viewer=c9f35116-4b38-4d0a-960c-a9d99724ed70"
  thecolab.allowed_domains: "onlineservices.gdc.govt.nz"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gisborne impounded dogs

Read the public register linked from [Lost and found dogs](https://www.gdc.govt.nz/services/dogs-and-animals/dogs/lost-and-found-dogs).
The site refuses some cloud servers. Run it from a home connection.
From this skill folder run an example with the dog's description.

```bash
python3 scripts/cli.py --breed mastiff
python3 scripts/cli.py --colour tan --json
python3 scripts/cli.py --breed 'huntaway cross' --colour 'black & tan' --sex female
```

Omit filters for all entries. Combined filters must all match. Use
`--impound-id` for an exact ID or `--sex male` or `--sex female` for an exact sex.
Breed and colour substrings ignore case, macrons, quotes and dashes. Breed
`X` matches `cross`. Colour separators include spaces, /, & and “and”.
Searching for a separator alone matches only its literal spelling.
A listing may disappear or a search may have no matches. Neither outcome establishes custody.

- Report the impound ID, local intake time, breed, colour, sex, age and desexed
  field as published. Null fields mean unknown. Similar descriptions can appear
  under distinct IDs. Dog names and microchip numbers are omitted.
- Cite Gisborne District Council, copyright, register URL and UTC retrieval
  time. `impounded_local` uses Pacific/Auckland wall time by assumption.
  `latest_data` is the latest verified intake before filtering. The register's revision
  time and whether entries are still current are unknown.
- JSON `results` contains the matching entries. `meta.total` counts all listed
  rows and `matched` counts results. Report `partial`, `skipped_count` and the
  `skipped` row positions and IDs when present. The source shows one table without an
  independent total. An intact table with an empty body returns a warning. A missed
  search in a populated table or unexpected layout is an error. Never identify an owner or infer release, adoption or a match to
  a particular animal. See [source notes](references/source-notes.md).

[Council terms](https://www.gdc.govt.nz/terms-and-conditions) allow non-commercial personal or internal business use. Commercial exploitation and resale are prohibited. Reproduce accurately, avoid derogatory or misleading use and acknowledge the source and copyright of Gisborne District Council. Marks are excluded.

The robots.txt request returned a council webpage, so crawl rules are unknown.
