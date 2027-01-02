---
name: au-spotlight
description: "Look up Spotlight Australia fabric, craft and home stores by suburb or state. Read local standard and special opening hours, address and listed services for one branch. Personal non-commercial use only. No live open status or stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Spotlight Australia"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.spotlightstores.com/en-au/store-finder"
  thecolab.allowed_domains: "www.spotlightstores.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Spotlight Australia store hours

Personal non-commercial use only. Run with Python 3.10+ and no login.
Use search to get a store ID before looking up the branch page.

```bash
python3 skills/au-spotlight/scripts/cli.py search "Box Hill" --state VIC --json
python3 skills/au-spotlight/scripts/cli.py hours s002
python3 skills/au-spotlight/scripts/cli.py hours s057 --json
```

- Search accepts a branch name fragment and/or state abbreviation.
  It filters the Australian store sitemap locally by URL slug. No filters
  returns all candidate links. Directory entries can be outdated or refer
  to online listings. Counts refer to links only. Confirm the branch with
  hours. No postcode or proximity search.
- Hours reads the sitemap and the selected store page. Keep standard and
  special hours together. Times are local to the branch. Queensland, WA
  and NT have no daylight saving. Special dates omit the year, so never
  assume the applicable year or whether the branch is currently open.
  A null service list or special schedule means unknown.
- Both commands accept `--json`. Retrieval time is UTC. Search latest_data
  is the latest sitemap modification date among matches. It does not
  date the hours. No hours update date is given. Neither source is paged.
- Errors exit 2 for invalid input or no match, 4 for blocks, 5 for outages
  and 6 for incompatible data. Respect retry_after where provided.

[Spotlight's Australian terms](https://www.spotlightstores.com/en-au/terms-and-conditions)
limit content use, including downloads and printing, to personal,
non-commercial purposes. Do not redistribute store content.
See [source notes](references/source-notes.md).
