---
name: brisbane-recycling-hubs
description: "Find community recycling and composting hubs in Brisbane, Queensland, Australia by item, suburb or area. Includes trial hubs and resource recovery centre links. Excludes household bin schedules, live acceptance, opening hours and charges."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/community-recycling-hub-locations/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane community recycling and composting

Read Brisbane City Council's [recycling](https://data.brisbane.qld.gov.au/explore/dataset/community-recycling-hub-locations/)
or [composting](https://data.brisbane.qld.gov.au/explore/dataset/community-composting-hub-locations/)
directory. Run from this skill folder.

```bash
python3 scripts/cli.py --kind recycling --item 'Blister packs'
python3 scripts/cli.py --kind compost --suburb Lota --json
python3 scripts/cli.py --kind recycling --bbox 153.15,-27.52,153.16,-27.51 --format geojson
```

- Choose one kind. Optional exact suburb and item labels ignore case
  and repeated spaces. Recycling labels include Mobile phones, Batteries,
  X-rays and Eye glasses. A bad item returns the listed labels.
  Use west,south,east,north in WGS84 decimal degrees for inclusive map bounds.
- Give name, category including trial status, address, listed suburb and
  published items. Resource recovery centres link to separate information.
  Their item lists are unknown here. An item search excludes them. State
  the directory-wide link-only count. Compost sites have no per-site item list.
- Preserve the selected directory's suburb even if another directory
  describes the same location differently. Never infer live acceptance,
  operating hours, access rules, fees or capacity from a listing.
- Include all matches, the inventory count, source URL, council update
  date (Brisbane AEST, UTC+10) and UTC retrieval time. Each directory
  is checked in one page.

Credit Brisbane City Council under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Data is filtered and item lists split. See `references/source-notes.md`.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
