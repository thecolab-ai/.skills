---
name: au-arena-projects
description: "Search Australian Renewable Energy Agency (ARENA) projects by title, lead organisation, technology or state. Returns ARENA funding and total project value in AUD, project dates and source links. No application rounds or payment history."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Renewable Energy Agency"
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
  thecolab.source_url: "https://arena.gov.au/projects/"
  thecolab.allowed_domains: "arena.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ARENA project funding

Search [ARENA projects](https://arena.gov.au/projects/) from this skill folder.

```bash
python3 scripts/cli.py "Project Zero Pilot"
python3 scripts/cli.py "Hunter Valley Hydrogen Hub" --json
python3 scripts/cli.py --state WA --json
python3 scripts/cli.py "electric vehicles" --state NSW --json
```

Use `--state` for an exact API state or territory label. It accepts full names,
standard abbreviations, National and Australia-wide. Use it alone or with a
case-insensitive substring of the title, lead, technology label or state.
Bare text such as `WA` also matches Wales. A missing label cannot match.
Report `primary_location` separately when available. It can name a locality
or differ from the state classification. Neither field lists all project sites.

- Give the title, lead, link, project dates and separate AUD figures for ARENA
  funding and total project value. Quote any row warning. The site rounds
  amounts for display. These are published values, not payment records.
- Dates are calendar dates as recorded in the API. Pages may display only a
  month. A blank end date is unknown. Do not infer completion or availability.
- Include the UTC retrieval time, project edit time, returned count and total.
  The lookup reads all project API pages in descending ID order. Its count
  can differ from the projects banner. Never use it as a funded-project count.
  Report a stale warning or partial result with the number and IDs skipped.
  Include `skipped_positions` for records without a usable ID.

Credit Australian Renewable Energy Agency. [Terms of use](https://arena.gov.au/terms-of-use/)
specify CC BY 2.5 Australia except the Commonwealth Coat of Arms and where
otherwise noted. Results filter fields and normalise dates and labels.
[Robots.txt](https://arena.gov.au/robots.txt) disallows automated access to this
path for GPTBot and some other crawlers. Check that your use is allowed.
See [source notes](references/source-notes.md).
