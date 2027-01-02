---
name: brisbane-park-mowing
description: "Check Brisbane City Council park mowing in Queensland, Australia. Find recorded grass cuts, incomplete service and planned work windows by park name, park number or suburb. No booking or guaranteed service dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/work-schedules-grass-cutting/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane park mowing

Read [council grass cutting records](https://data.brisbane.qld.gov.au/explore/dataset/work-schedules-grass-cutting/).
Run in this skill directory.

```bash
python3 scripts/cli.py --park 'Breakwater Park' --limit 2
python3 scripts/cli.py --number D1917 --limit 2 --json
python3 scripts/cli.py --suburb 'New Farm' --limit 1
```

- Pick one exact park name or mowing location, council park number or
  suburb. Matching handles macrons, curly apostrophes, repeated spaces
  and dash styles. Some locations lack a park name or number.
  Use the suburb to discover the council spelling and distinct sections.
- State the service date, outcome and percentage together. A record can
  mean no service or a partial cut. A park may have multiple locations.
  These are recent service records, newest first. No full history is implied.
- Report any site and safety issues alongside the visit. The same issue
  can appear on full and missed cuts. Only attribute an unplanned reason
  when the source supplies one.
- Quote next cut and scheduled window separately as published. Plans can
  change with weather, appear on several records, differ or be past.
  Missing dates are unknown. Never infer completion from a plan.
- Include Brisbane dates (AEST, UTC+10), upload and retrieval timestamps
  (UTC), source link and row counts. Use `--limit` (1–100, default 20)
  and the returned `next_offset` with `--offset` until null. Counts refer
  to matching rows. A page may cover only some parks or visits.

Credit Brisbane City Council under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Selected fields have been renamed and reformatted. See `references/source-notes.md`.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.

A verified list with zero visits exits 0. Check the source before assuming there are none.
