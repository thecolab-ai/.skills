---
name: nz-wellington-water-projects
description: "Find planned, current and finished pipe renewals, watermain replacements, wastewater and stormwater upgrades, reservoirs and pump station projects in Wellington City, Porirua, Lower Hutt and Upper Hutt suburbs, with each project's published stage, start and end dates and latest update from Tiaki Wai (Wellington Water). Covers the selected projects on its website only. Not for burst pipes, water outages or repair jobs, council road works or project budgets."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "infrastructure"
  thecolab.source_owner: "Tiaki Wai (formerly Wellington Water)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.tiakiwai.co.nz/water-networks/projects-2/projects"
  thecolab.allowed_domains: "www.tiakiwai.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington region water projects

Projects on [Tiaki Wai's project list](https://www.tiakiwai.co.nz/water-networks/projects-2/projects):
drinking water, wastewater and stormwater work in Wellington City, Porirua, Lower Hutt and Upper Hutt.
The operator was formerly called Wellington Water.

## Commands

Run from this directory. Both commands accept `--json`.

```bash
python3 scripts/cli.py projects --place Newtown
python3 scripts/cli.py projects --stage "In progress" --type Renewals --since 2026-12-01 --json
python3 scripts/cli.py project tbwm --updates 2
```

- `projects` lists published projects, most recently updated first. `--place` looks in the suburb tags,
  titles and descriptions. `--stage` is Upcoming, In progress, Paused or Completed.
- `project` takes a `project_id` from the list, or a title that matches only one project. It adds the start
  and end dates and the newest updates. Raise `--updates` for older ones.

## Answering

- `last_updated` is when the project page changed. It is not a construction date.
- The stage, dates and updates come from different parts of the page and can disagree. In December 2026 the
  Newtown wastewater upgrades were still labelled Upcoming while updates described finished work.
  Report each one as published.
- Give the project link so people can check contacts and access details. The skill leaves contacts out.
- No match means only that no published project names that place. The operator does more work than it lists.
- If `partial` is true, name the skipped projects or say that some updates could not be read.
- For faults and repair jobs use `tiakiwai-water-nz`.

## Terms

© Tiaki Wai. The [terms](https://www.tiakiwai.co.nz/about-us/who-we-are/terms-and-conditions) allow
personal, informational or non-commercial use, reproduced accurately, with the source and
its copyright acknowledged. Commercial use needs the operator's permission.

See [source notes](references/source-notes.md) for how the pages are read.
