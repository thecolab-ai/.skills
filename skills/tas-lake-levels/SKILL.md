---
name: tas-lake-levels
description: "Look up Hydro Tasmania lake levels across Tasmania, Australia. Find metres from full, spilling comments, regional tables, update date and chart links for lakes, lagoons and ponds. No depth, storage percentage, predictions or safety advice."
license: MIT
compatibility: "Requires Python 3.10+, system timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Hydro Tasmania"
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
  thecolab.source_url: "https://www.hydro.com.au/water/water-information"
  thecolab.allowed_domains: "www.hydro.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hydro Tasmania lake levels

```bash
python3 skills/tas-lake-levels/scripts/cli.py --json
python3 skills/tas-lake-levels/scripts/cli.py --lake Cethana --json
python3 skills/tas-lake-levels/scripts/cli.py --region "South West"
```

- Use a lake name substring or a complete region name, case-insensitive.
  Filters combine locally. One request reads all seven regional tables.
- Quote the reading as **metres from full**, preserving the decimal string.
  Report spilling only when the comment says so. A null comment leaves it
  unknown. Link to the supplied chart for historical context.
- Include the table update date, interpreted as Tasmania local time
  (Australia/Hobart, AEST or AEDT), and UTC retrieval time. The table gives
  no measurement hour. Data is raw, unchecked telemetry. Hydro Tasmania
  does not guarantee accuracy, completeness or updates. No predictions,
  navigability assessments, flood warnings or advice.
- Keep the copyright notice in `meta.copyright` intact. Credit
  [Hydro Tasmania](https://www.hydro.com.au/water/water-information#lake_levels).
  Its [terms](https://www.hydro.com.au/water/water-information#terms) license
  published water information under CC BY 3.0 Australia unless otherwise noted,
  excluding logos, images and trademarked materials.
  [robots.txt](https://www.hydro.com.au/robots.txt) disallows automated access to this path for named agents.
  Check that your use is allowed. See [source notes](references/source-notes.md).
