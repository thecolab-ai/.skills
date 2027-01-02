---
name: nz-student-allowances
description: "Look up New Zealand StudyLink Student Allowance weekly gross and net rates by household category and the Student Loan living cost maximum in the 1 April 2026 adjustment, including the published transition weeks. No eligibility decisions, personal payments or later rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Social Development"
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
  thecolab.source_url: "https://www.studylink.govt.nz/about-studylink/news/2026/changes-to-payments-from-1-april-2026.html"
  thecolab.allowed_domains: "www.studylink.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# StudyLink weekly rates from 1 April 2026

Read the Ministry of Social Development's [18 March announcement](https://www.studylink.govt.nz/about-studylink/news/2026/changes-to-payments-from-1-april-2026.html).
Run from this skill directory.

```bash
python3 scripts/cli.py --group single
python3 scripts/cli.py --group couple-under-children --json
python3 scripts/cli.py --group loan
```

Omit the group for both tables. Group names accept spaces or dashes and
ignore case, accents and quotation marks. Report any `skipped_count` and
the affected categories from `skipped`, which cover both tables. The categories come from
the announcement. Never infer which one applies to a person.

| Group | Published category |
| --- | --- |
| single | Single without dependent children |
| single-parent | Single with dependent children |
| couple-earning | Couple in the stated combined income band |
| couple-under | Couple under the stated income threshold without dependent children |
| couple-under-children | Couple under that threshold with dependent children |
| loan | Student Loan living cost component only |

Report NZD per week with the full household, income and category wording,
including “each” or “up to”. Keep gross separate from net after tax at M.
The loan is a borrowing maximum. Never add amounts, calculate personal
entitlements or infer payment dates. StudyLink pays in arrears and
describes a transition period. Use `meta.payment_transition` for the
announcement’s general schedule, keeping the Easter exception with its
week. An empty list means the schedule could not be verified. Cite the effective date in New Zealand,
the source and retrieval time in UTC. This dated release may be superseded.

Credit © Crown via Ministry of Social Development. Indicate trimming,
filtering and formatting. [Copyright statement](https://www.studylink.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html)
licenses reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
unless otherwise stated. Logos, emblems, trademarks, photography, imagery
and design elements require permission.

See [source notes](references/source-notes.md).
