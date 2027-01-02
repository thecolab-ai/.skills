---
name: qld-social-housing
description: "Look up Queensland social housing register counts in Australia by first-choice council, assessed need and active or inactive status. Reports applications and people listed on them. No waiting time estimates, eligibility or individual records."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Queensland Department of Housing and Public Works"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/social-housing-register"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland social housing register

Read the latest quarterly snapshot from [Queensland Open Data](https://www.data.qld.gov.au/dataset/social-housing-register).
Run in the skill folder. No filter gives statewide totals by need and status.
A case-insensitive council substring returns separate groups for each match.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --council Brisbane --json
python3 scripts/cli.py --council "Gold Coast"
```

- Report the register date (`meta.latest_data`, Queensland AEST, UTC+10 year-round)
  and UTC retrieval time. The council is the household's **first locational
  preference**. Its current address and any other preferences are outside scope.
- `ACTIVE` means ready for an offer if housing is available. `INACTIVE` means
  the applicant has indicated they are not yet ready. Both count in totals.
  Retain the assessed need label. Only observed combinations appear.
- Count applications and people listed on applications separately. The latter
  may count a person more than once. Neither is a wait time or number of
  properties needed. No personal records, allocation decisions or estimates.
- JSON includes the data and explanatory notes links, register application
  count, matched totals, number of groups returned and completeness flag.

© State of Queensland (Department of Housing and Public Works). Register
data grouped and reformatted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
For the open data API, robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
