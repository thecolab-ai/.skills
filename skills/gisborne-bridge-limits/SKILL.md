---
name: gisborne-bridge-limits
description: "Look up Gisborne District Council’s posted heavy vehicle bridge limits in Tairāwhiti, New Zealand. Search road or bridge names for axle and gross weight, Class 1 percentages, speed and spacing notes. No temporary restrictions, routing, vehicle checks, safety or permission decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "gisborne"
  thecolab.place: "gisborne"
  thecolab.category: "transport"
  thecolab.source_owner: "Gisborne District Council"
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
  thecolab.source_url: "https://www.gdc.govt.nz/services/roads/bridge-weights-and-speeds"
  thecolab.allowed_domains: "www.gdc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# Gisborne bridge limits

Read [Gisborne District Council’s bridge weights and speeds](https://www.gdc.govt.nz/services/roads/bridge-weights-and-speeds)
from this directory. The site sometimes refuses cloud servers (HTTP 403).
Use a New Zealand home connection when blocked.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --road Wharekopae
python3 scripts/cli.py --bridge Wigan --json
```

Omit filters for the full published table. Optional road and bridge filters
match exact printed names ignoring case and can be combined. Preserve the
route position range in metres to distinguish structures. A missing match
leaves limits unknown.

Report the road, bridge, position, axle and gross limits in kg, gross
percentage as printed relative to Class 1 (44 tonnes), speed in km/h and
any speed or spacing note. Report row warnings verbatim. Blanks, N/A and dashes are unknown (JSON null).
Preserve the council's spelling and class labels. Never convert percentages
to weights, determine vehicle eligibility or infer a bridge is open or safe.

Return the source URL, page modification timestamp (`meta.latest_data`,
NZ local with offset) and UTC retrieval time. Current validity is unknown.
[Temporary restrictions](https://www.gdc.govt.nz/services/roads/road-information)
are published separately and are outside this table. This lookup excludes
NZTA 50MAX and HPMV route layers.

## Reuse

Attribute © Gisborne District Council. The [terms](https://www.gdc.govt.nz/terms-and-conditions)
permit non-commercial personal or internal business use and accurate
informational reproduction with credit to the source and copyright holder.
No sale, commercial exploitation, derogatory or misleading use. Marks and
logos require permission. See [source notes](references/source-notes.md).

Council robots.txt excludes search and system paths. This lookup reads the published page directly.
