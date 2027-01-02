---
name: qld-speed-cameras
description: "Look up Queensland, Australia mobile speed camera and road safety trailer sites by road, locality or site code in QLD Police open data snapshots. Includes Active and Parked labels. No live deployments or fixed cameras."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "QLD Police"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://queensland.opendatasoft.com/explore/dataset/active-mobile-speed-camera-sites/"
  thecolab.allowed_domains: "queensland.opendatasoft.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland mobile speed camera sites

Read one Queensland Police snapshot at a time from the skill folder.

```bash
python3 scripts/cli.py mobile --search Cooktown --limit 3
python3 scripts/cli.py trailer --search Kallangur --json
python3 scripts/cli.py mobile --code 778980102 --label Parked --json
```

- Choose `mobile` for the portable, marked and covert camera site list or
  `trailer` for road safety camera trailer sites. Keep the two registers
  separate. The snapshots may cover different quarters.
- Combine a case-insensitive substring of the published road and locality
  (`--search`), exact site code (case-insensitive) and `--label Active` or
  `--label Parked`. Use the source spelling, including abbreviations like Hwy.
  Multiple codes can share a description.
- Quote the code, description, label and site type where supplied. These
  records cannot establish a camera's presence, absence or operation.
  No coordinates, fixed camera list or deployment schedule are included.
- Return the processing and retrieval times in UTC. Queensland uses
  AEST (UTC+10 all year). Processing time is the date of the portal copy.
  Individual site dates are unknown. Both lists are described as quarterly.
  Highlight the stale warning for copies processed over 92 days ago.
- Filter the complete export locally. Results sort by code as text. Limit
  defaults to 20 (1–5000). Report total matches and any truncation.
  JSON returns `meta` and `results`.

Credit QLD Police for the [mobile](https://queensland.opendatasoft.com/explore/dataset/active-mobile-speed-camera-sites/)
and [trailer](https://queensland.opendatasoft.com/explore/dataset/active-mobile-speed-camera-trailer-sites/)
directories, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Results are filtered with fields renamed. The portal's
[robots.txt](https://queensland.opendatasoft.com/robots.txt) disallows
automated access to this API path. Check that your use is allowed.
See `references/source-notes.md` for differences between portal copies.
