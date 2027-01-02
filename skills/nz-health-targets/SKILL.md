---
name: nz-health-targets
description: "Look up New Zealand national, regional and district health target percentages in Health NZ's July to September 2026 fact sheets, including emergency department stays and provisional access to primary care. No live waits, counts, rankings or individual predictions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://static.info.content.health.nz/docs/publications/health-targets-factsheet-q1-2026-27.docx"
  thecolab.allowed_domains: "static.info.content.health.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Health NZ quarterly target results

Read the accessible fact sheets for [July to September 2026](https://www.healthnz.govt.nz/publications/health-targets-performance-resources-2026-27),
published 15 December 2026. Run from this skill directory.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --level district --area Canterbury --target ed --json
python3 scripts/cli.py --level region --area Central
```

The default is all six national percentages. Select `--level region`
or `--level district` to see the complete area lists. Match the full
district name or a unique region prefix, ignoring case, punctuation
and macrons. Targets are `immunisation`, `ed` (shorter emergency
department stays), `cancer`, `fsa` (first specialist assessment),
`elective` and `primary`.

- Report the period, exact indicator and area, percentage, source and
  UTC retrieval time. These are historical results. Exclude milestones,
  volume tables, change figures and any inference of current wait times.
- Preserve the primary care caveat. This provisional measure covers
  eligible appointments scheduled within seven calendar days of request.
  Patients may have multiple appointments. Exclusions, practice software
  and PHO funding geography affect interpretation.
- Attribute © Crown via Health New Zealand | Te Whatu Ora under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) as stated
  on the publication page. Indicate filtering and formatting.
- The publication site's robots.txt disallows automated access except
  for named search engines. Only the separate static file host is
  requested. Its robots.txt returned HTTP 403. Check that your use is allowed.

See [source notes](references/source-notes.md).
