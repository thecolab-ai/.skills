---
name: nt-speed-cameras
description: "Look up fixed speed and red light camera locations in the Northern Territory, Australia by road or camera number. Returns the published direction, speed limit or red light only label and status. Excludes mobile sites and live enforcement."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nt.gov.au/driving/management/speed-cameras"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory fixed cameras

Run from the skill folder to read [NT Government fixed camera locations](https://nt.gov.au/driving/management/speed-cameras).

```bash
python3 scripts/cli.py --road 'Berrimah Road'
python3 scripts/cli.py --id 9005 --json
```

Omit both filters to list all published fixed cameras. Use an exact numeric ID or a case-insensitive location substring. Slashes and repeated spaces are treated as word breaks. The table has road names and descriptions without coordinates.

Quote the ID, both roads in source order, description including direction, speed limit text, status **as listed**, page modification date, retrieval time in UTC and source link. Keep opposite directions separate. A red light only entry has no numeric speed limit. A numeric speed entry alone does not establish red light coverage.

The page date may be old. Generation time in Darwin (ACST) describes page delivery. Current operation, mobile deployments and speed limits on the ground are unknown. Report any partial coverage. A miss cannot establish absence. Access may intermittently return HTTP 403.

[NT Government copyright](https://nt.gov.au/page/copyright-disclaimer-and-privacy) limits reproduction and reuse to fair dealing for private study, research, criticism or review, or express Creative Commons terms. No CC licence was identified for this list. See [source notes](references/source-notes.md).
