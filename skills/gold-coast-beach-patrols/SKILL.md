---
name: gold-coast-beach-patrols
description: "Look up City of Gold Coast, Queensland, Australia beach patrol schedules, tower locations and reported tower status by beach name. Includes seasonal and surveillance-only notes. No live confirmation or safety verdict."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "outdoors"
  thecolab.source_owner: "City of Gold Coast"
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
  thecolab.source_url: "https://www.goldcoast.qld.gov.au/Things-to-do/Gold-Coast-beaches/Beach-locations"
  thecolab.allowed_domains: "www.goldcoast.qld.gov.au,mobileapp.goldcoast.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gold Coast beach patrols

Use only for personal or educational information. Read the council's
listed patrol schedules, locations and tower reports. **Neither source
gives an update time.** Freshness is unknown. A tower status cannot
confirm a flagged area, a patrol now, a beach closure or safe swimming.

```bash
python3 skills/gold-coast-beach-patrols/scripts/cli.py beaches --json
python3 skills/gold-coast-beach-patrols/scripts/cli.py patrol "Currumbin Alley"
python3 skills/gold-coast-beach-patrols/scripts/cli.py patrol "Palm Beach South" --json
python3 skills/gold-coast-beach-patrols/scripts/cli.py patrol "Narrowneck" --json
```

- Use a full name from `beaches`. Include all matches when names differ only in accents or punctuation.
  Include the beach notice, all location and schedule text, any seasonal
  and surveillance-only restrictions, retrieval time and source links.
  Times are Queensland local (AEST, UTC+10 all year).
- `reported_status` is an undated observation from the council website's
  tower feed. Null means unknown. Quote it separately from scheduled
  hours. Never infer a missing status from the schedule or adjacent towers.
- For a patrol lookup, `meta.complete` is false if reports are missing or
  the page's patrol count differs from the towers listed. Include
  `meta.gaps` in the answer. Where council explicitly describes an
  unpatrolled beach, return the notice and no towers.

[Council beach directory](https://www.goldcoast.qld.gov.au/Things-to-do/Gold-Coast-beaches/Beach-locations)
© Council of the City of Gold Coast. [Terms of use](https://www.goldcoast.qld.gov.au/Terms-of-Use)
restrict material to personal or educational information purposes. No
commercial use or distribution of material or derivatives for commercial
purposes. Include the copyright notice with any copy. Do not present
modified material as Council material without prior written permission.
The mobile feed host returned HTTP 403 for robots.txt, so its directives
could not be verified. See [source notes](references/source-notes.md).
