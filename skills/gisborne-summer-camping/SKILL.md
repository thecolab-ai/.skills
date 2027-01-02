---
name: gisborne-summer-camping
description: "Check Gisborne District Council summer camping listings in Tairāwhiti, New Zealand, including beach and park opening labels, seasonal dates, permit requirements and campsite rules. Excludes real-time occupancy, bylaw mapping, permit applications and safety assessments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "gisborne"
  thecolab.place: "gisborne"
  thecolab.category: "sport-and-recreation"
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
  thecolab.source_url: "https://www.gdc.govt.nz/recreation/camping/summer-camping"
  thecolab.allowed_domains: "www.gdc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gisborne summer camping

Read the [seasonal directory](https://www.gdc.govt.nz/recreation/camping/summer-camping)
from this folder. Use a substring of the listed site name or omit it
to list every card. Case and macrons are ignored.

```bash
python3 scripts/cli.py --site Loisels
python3 scripts/cli.py --site Bay --json
```

- Report the council's summer camping label, site link, season statement,
  period, directory modification timestamp (`latest_data`), source and UTC
  retrieval. Dates are local to Pacific/Auckland. Keep the specific label
  even when the general season is open. An overnight closure says nothing
  about day visits. Conditions can change after the page update.
- Include the permit requirements and district campsite rules. Preserve
  vehicle, toilet, setback and refund wording. The individual pages may
  have additional conditions. No capacity, safety or permission decisions.
  No permit form is opened. Use `nz-camping-dog-rules` for bylaw maps.
- Report matches out of all cards and any skipped sites. No match or
  an off-season warning leaves access unknown. One page, no paging.

[Council terms](https://www.gdc.govt.nz/terms-and-conditions) allow
personal non-commercial or internal business use. Informational reproduction
must be accurate, acknowledge Gisborne District Council copyright and avoid
misleading or derogatory use. No selling or commercial exploitation.

See [source notes](references/source-notes.md). JSON uses
`scripts/provenance.py`. Use `scripts/test_contract.py` offline and
`scripts/smoke_test.py` live.

Council robots.txt excludes search and system paths. This lookup reads the published page directly.
