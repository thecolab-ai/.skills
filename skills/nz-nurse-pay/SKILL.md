---
name: nz-nurse-pay
description: "Look up New Zealand Health NZ / Te Whatu Ora registered and enrolled nurse annual salaries by pay step and effective date under the 2026–27 NZNO collective agreement. Excludes senior scales, allowances, progression and individual eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "New Zealand Nurses Organisation"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.nzno.org.nz/groups/te_whatu_ora"
  thecolab.allowed_domains: "www.nzno.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Health NZ nurse salaries

Read the [NZNO agreement page](https://www.nzno.org.nz/groups/te_whatu_ora)
and the linked Health NZ / Te Whatu Ora nursing and midwifery collective
agreement, page 14. Run from this directory.

```bash
python3 scripts/cli.py registered --json
python3 scripts/cli.py enrolled --step 5
```

- Use `registered` for clause 8.0.1, steps 1–7 including New Graduate,
  and `enrolled` for clause 8.0.2, steps 1–5, which also covers obstetric,
  Karitane and assistant nurses. Omit `--step` to see the whole scale.
- Quote the clause, step label and annual NZD salary with each effective
  date (Pacific/Auckland). The table includes a prior rate and a scheduled
  increase. Preserve the enrolled step 5 footnote. Its adjustment is
  already included.
- Cite the PDF URL, agreement term from 1 March 2026 to 31 October 2027
  and UTC retrieval time. `latest_data` is the agreement start date.
  No determination of coverage, progression, individual pay or tax.
  Excludes other scales, allowances and penal rates.
- State `returned` versus `total` steps. If `partial`, name the skipped
  steps as unknown. See [source notes](references/source-notes.md).

[NZNO](https://www.nzno.org.nz/groups/te_whatu_ora) states copyright NZNO.
Its [privacy statement](https://www.nzno.org.nz/about_us/privacy) gives
no open licence for the agreement. Check permission for redistribution
or commercial reuse. The code licence applies only to the skill.
