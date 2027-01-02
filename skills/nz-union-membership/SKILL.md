---
name: nz-union-membership
description: "Look up how many members a New Zealand trade union reported and whether it filed its annual membership return. Use for \"how many members does the PSA have\", \"is E Tū growing\", \"which unions didn't file a return\", \"biggest unions in NZ\", \"union membership by industry and gender\" or \"union density\". Covers every registered union at 1 March, 2021 to 2025 reports. Not for collective agreement coverage, joining or fees, union contact details, CTU affiliation or current registration status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Registrar of Unions, Companies Office, MBIE"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.companiesoffice.govt.nz/all-registers/registered-unions/annual-return-membership-reports/"
  thecolab.allowed_domains: "www.companiesoffice.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ union membership

Members each registered union reported at 1 March, from the Registrar of Unions' annual reports.

```bash
python3 scripts/cli.py union "nurses"
python3 scripts/cli.py union PSA --history --json
python3 scripts/cli.py list --limit 10
python3 scripts/cli.py list --not-filed --year 2024
python3 scripts/cli.py industry health --year 2025
python3 scripts/cli.py totals --json
python3 scripts/cli.py years
```

- Without `--year`, commands use the latest report. Say which 1 March the figure is for: the report comes out up to a
  year later.
- `union` matches words in the legal name, then initials (PSA, NZNO, PPTA). Check the full name returned.
- `--history` reads five reports, five seconds apart as the site asks. Allow 40 seconds. Unions merge and change names,
  so search the older name too. If a year cannot be read, the answer is partial and names it.
- `filed: false` is the report's `N/R`, no annual return for that year. `members` is then null. **Never call it zero
  members**, and it does not show that the union closed. Quote `footnote` when there is one.
- `filed: null` is a dash that the source does not explain.
- `industry` counts are of union members. Reports before 2025 publish no industry total, so none is given.
- `totals` gives published national percentages. For 2025 the report's text (18.39% of employees, up 2.19%) and its
  table (18.15%, up 0.82%) disagree. Give both or say which.

Not covered: people covered by a collective agreement, union fees, contacts, CTU affiliation, or whether a union is
registered today.

Reuse: [CC BY 4.0](https://www.companiesoffice.govt.nz/about-us/copyright/), credit MBIE. The licence leaves out
register contents and public notices. MBIE does not warrant the report is free of error.
Page layout and checks are in [source notes](references/source-notes.md).
