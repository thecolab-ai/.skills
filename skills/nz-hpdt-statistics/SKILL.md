---
name: nz-hpdt-statistics
description: "Look up New Zealand Health Practitioners Disciplinary Tribunal (HPDT) statistics by year or profession, including charges received, guilty findings, withdrawals and incomplete cases. Excludes individual decisions, practitioner records and complaints to other agencies."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "New Zealand Health Practitioners Disciplinary Tribunal"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.hpdt.org.nz/Statistics/Annual-Statistics"
  thecolab.allowed_domains: "www.hpdt.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# HPDT annual statistics

Use the [Tribunal annual table](https://www.hpdt.org.nz/Statistics/Annual-Statistics)
to look up counts by profession and year. Run from this skill folder.

```bash
python3 scripts/cli.py --year 2025 --profession Nurses --json
python3 scripts/cli.py --year 2023
python3 scripts/cli.py --profession "Medical Practitioners" --json
```

Use either or both filters. A year returns every profession listed for that
year. Use the full profession name in singular or plural. It returns
all its dated rows unless a year is given. An absent row is an error.

- Repeat the year and profession as listed. The table gives no reporting
  boundaries or time zone. These are counts under the original column
  labels. They do not measure unique people or rates of misconduct.
- Preserve explicit zeros. A blank is unknown (`null`). The columns may
  overlap or disagree. For example, the 2025 Nurses row showed 8 charges
  received and 9 not completed on 23 December 2026. Preserve any row warning.
- `meta.total` counts all table rows. `matched` counts returned rows.
  If `partial`, give `skipped_count` and the rows in `skipped`.
  Mention `undated_excluded` when reporting on the professions it names.
  The source uses one table and has no independent row count.
- Cite the Tribunal, source URL, newest table year (`latest_data`) and UTC
  retrieval time. The page has no revision date. The latest year may be
  incomplete and earlier findings may change. Do not describe the counts
  as final decisions or infer outcomes for individual practitioners.

The [source page](https://www.hpdt.org.nz/Statistics/Annual-Statistics)
states copyright 2017, New Zealand Health Practitioners Disciplinary Tribunal.
No general reuse licence was found. Check permission before redistribution
or commercial use. See [source notes](references/source-notes.md).
