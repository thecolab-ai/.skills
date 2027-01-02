---
name: qld-gaming-machines
description: "Look up monthly Queensland, Australia pokies statistics for clubs and hotels statewide or by council or SA2. Returns approved and operational sites and electronic gaming machines plus published metered win (player losses) in AUD. No individual venues, live counts or estimated suppressed values."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "government"
  thecolab.source_owner: "Queensland Department of Justice"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/total-queensland-gaming-machine-data"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland gaming machine statistics

Read one published calendar month (Queensland AEST, UTC+10). Use the statewide
series for the state total. The optional region filters are case-insensitive
substrings of the published names. They select different files.

```bash
python3 skills/qld-gaming-machines/scripts/cli.py 2026-11
python3 skills/qld-gaming-machines/scripts/cli.py 2026-11 --lga Brisbane --json
python3 skills/qld-gaming-machines/scripts/cli.py 2026-11 --sa2 Brisbane --json
```

- Report the area level and full name. A local government area and a statistical
  area level 2 (SA2) can share words but cover different places. Boundaries may change.
- Approved sites are venues authorised to operate machines. Approved machines
  are the authorised maximum. Operational counts refer to the last day of the
  month. Preserve the published values even where historical counts appear inconsistent.
- Metered win is money lost by players in AUD during the month. Quote the
  published decimal. Blank cells and “Not Released” are null, distinguished by
  `publication`. Never reconstruct suppressed values or infer a zero.
- Include the month on each row, source, UTC retrieval time and latest month
  in that file. A missing area or period is an error. Historical releases may
  change. See [source notes](references/source-notes.md) for definitions and checks.

© State of Queensland (Department of Justice). The
[state](https://www.data.qld.gov.au/dataset/total-queensland-gaming-machine-data)
and [LGA](https://www.data.qld.gov.au/dataset/gaming-machine-data-by-local-government-areas)
series use [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
The [SA2 series](https://www.data.qld.gov.au/dataset/gaming-machine-data-by-statistical-area-2)
uses [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the source and
identify filtering and reformatting. The portal's [robots.txt](https://www.data.qld.gov.au/robots.txt)
disallows automated access to the metadata API path. Check that your use is allowed.

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
