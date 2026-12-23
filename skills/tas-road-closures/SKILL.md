---
name: tas-road-closures
description: "Look up Tasmania Police road closures and restrictions in Tasmania, Australia, by road or locality. Reads affected locations, access conditions, reasons, opening notes and review dates. No route planning, all-clear or travel advice."
license: MIT
compatibility: "Requires Python 3.10+, system timezone data and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Tasmania Police"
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
  thecolab.source_url: "https://www.police.tas.gov.au/community-alerts/"
  thecolab.allowed_domains: "www.police.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmania road conditions and closures

```bash
python3 skills/tas-road-closures/scripts/cli.py --json
python3 skills/tas-road-closures/scripts/cli.py --road Palana
```

- Start with the full [Tasmania Police board](https://www.police.tas.gov.au/community-alerts/).
  Use `--road` with a current road or place name to search the heading and
  affected location by case-insensitive substring. Spelling is as published.
  An unmatched name returns an error. It cannot establish that a road is open.
- Include the affected section, exact restriction, reason, authority if
  supplied, review date and expected opening text. Several entries can
  share a generic title. Review reminders may be old and do not imply reopening.
- The board timestamp is interpreted as Tasmania local time (Australia/Hobart,
  AEST or AEDT). The site prints no offset. Retrieval is UTC. Conditions
  can change before the board updates. No routing or emergency guidance.
- The page footer credits copyright to the Department of Police, Fire &
  Emergency Management. No page-specific reuse licence was found.
  The [Tasmanian Government copyright notice](https://www.tas.gov.au/codi)
  limits its standard permission to non-commercial use with owner and
  source attribution. See [source notes](references/source-notes.md).
