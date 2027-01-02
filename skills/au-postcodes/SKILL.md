---
name: au-postcodes
description: "Look up Australian postcodes by suburb or locality and state, or list places sharing a four-digit postcode. Uses Matthew Proctor’s community directory. May be outdated. Excludes removed entries, official Australia Post validation, delivery guarantees and postage rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Matthew Proctor"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.matthewproctor.com/australian_postcodes"
  thecolab.allowed_domains: "www.matthewproctor.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian postcode directory

Use `scripts/cli.py` for one lookup in [Matthew Proctor's community directory](https://www.matthewproctor.com/australian_postcodes).
Each query reads the directory page and its national CSV (about 9 MB).

```bash
python3 skills/au-postcodes/scripts/cli.py --postcode 0800 --json
python3 skills/au-postcodes/scripts/cli.py --locality Richmond --state QLD
```

- Supply all four digits including leading zeros, or an exact suburb or
  locality name ignoring case, accents, apostrophes, final full stops in
  abbreviations, repeated spaces and differences between hyphens and spaces.
  Either lookup can take a state or territory
  abbreviation. Omit the state to see namesakes across Australia.
- Report all matching records. Multiple postcodes can occur even for the
  same name in one state. `postcode_type` may be Delivery Area, Post Office
  Boxes or LVR (large volume receiver). The publisher no longer updates
  this field. `local_government_area` is the area listed for that record.
  Missing fields are unknown.
- This is a community snapshot. Current coverage and delivery eligibility
  are unknown. Do not treat results as official Australia Post validation.
  Include each `record_note` with the directory date (`meta.latest_data`)
  and UTC retrieval time. Record updates can predate the directory by years.
- `meta.total` counts readable matching CSV records after excluding entries
  marked Removed. The file is unpaged. `directory_rows` and `removed_rows`
  are national counts. No match means unknown. If partial, quote the
  warning and skipped row numbers.
- Exit 2 means invalid input or a verified filter miss, 4 blocked or rate limited, 5
  network failure and 6 changed or incomplete directory data.

© Matthew Proctor. The [publisher](https://www.matthewproctor.com/australian_postcodes)
lists Creative Commons Zero (CC0 1.0 Universal) for the dataset.
See [source notes](references/source-notes.md).

The site’s robots.txt excludes /search and permits the postcode directory.

A header-only file exits 6 unless the national total and all eight state and territory counts are zero. A filter miss exits 2 unless skipped rows could hide a match, in which case it exits 6.
