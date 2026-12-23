---
name: sa-power-outages
description: "Find South Australian power outages currently listed by SA Power Networks for a suburb or postcode, with event customer counts, start times and restoration estimates. Excludes future works, individual addresses and supply confirmation. Australian network access may be required."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "SA Power Networks"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://outage.apps.sapowernetworks.com.au/Outages/GetPublicisedCurrentOutages"
  thecolab.allowed_domains: "outage.apps.sapowernetworks.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SA Power Networks current outages

Read the [operator's map](https://outage.apps.sapowernetworks.com.au/OutageReport/OutageMap)
using Python 3 and the system Australia/Adelaide time zone database. This
site can refuse overseas connections, including home networks. Run from
an Australian connection if blocked.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

Run from this skill folder. Add `--area` followed by an exact suburb name
(case insensitive) or a four-digit postcode to filter locally.

- Quote the map update time and UTC retrieval time. The operator supplies
  local times without offsets. The CLI interprets them as Adelaide times
  with daylight saving. Restoration estimates can expire or be unknown.
  Neither state establishes that supply is restored.
- Keep the affected suburbs together. Each customer count applies across
  all listed suburbs in the event. Only current map entries are covered,
  including any entries flagged as maintenance. A missing match gives no
  information about supply to a property.
- For central Adelaide and North Adelaide the map can list streets. Use
  the suburb or postcode. [Source details](references/source-notes.md).

[SA Power Networks disclaimer](https://www.sapowernetworks.com.au/policies/disclaimer/)
reserves all rights and requires prior permission to reproduce content.
Use is at the user's risk. Report the requested facts with attribution.
Do not reproduce the map or descriptions. Fixtures use synthetic values.
