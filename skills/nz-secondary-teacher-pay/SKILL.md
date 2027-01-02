---
name: nz-secondary-teacher-pay
description: "Look up New Zealand secondary teacher base pay by trained or untrained salary step or printed qualification group in the 2025–27 collective agreement. Returns annual NZD for each rate period. No placement decisions, allowances, take-home pay or individual entitlements."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "PPTA Te Wehengarua"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://ppta.org.nz/collective-agreements/secondary-teachers-collective-agreement-stca/part-4-remuneration"
  thecolab.allowed_domains: "ppta.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Secondary teacher base salaries

Use [PPTA Part 4](https://ppta.org.nz/collective-agreements/secondary-teachers-collective-agreement-stca/part-4-remuneration)
for the New Zealand 2025–27 Secondary Teachers’ Collective Agreement.
Run from this skill folder.

```bash
python3 scripts/cli.py trained
python3 scripts/cli.py trained --step 10
python3 scripts/cli.py untrained --step U8 --json
python3 scripts/cli.py trained --group G3+
```

Omit filters for the full scale. Use steps 1 through 10 for trained
teachers or U1 through U10 for untrained teachers. Alternatively,
`--group G3+` returns rows explicitly labelled G3+, including E and M
suffixes. Use `--group G3+M` for the exact label. G3 and G3+ are distinct.
The matches do not establish which other steps someone may receive.

- Give annual base salary in NZD with its effective wording. The first
  column ends on the date shown. The next two start on their respective
  dates. These are NZ calendar dates. Report the page modification date
  and UTC retrieval time separately. Rates may be outdated or future.
- Preserve qualification labels as printed. A blank becomes null.
  `meta.scale_scope` gives the agreement's introduction to the selected
  scale. Report `partial`, `skipped_count` and `skipped` if either table
  contains unreadable steps.
  E denotes entry and M maximum. Never assign a person a group, step,
  agreement, increment or entitlement. Excludes units, allowances,
  actual earnings, primary and area school agreements.
- Attribute the filtered, reformatted text to © PPTA Te Wehengarua.
  The source footer licenses text under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Images are all rights reserved and excluded.

See [source notes](references/source-notes.md).
