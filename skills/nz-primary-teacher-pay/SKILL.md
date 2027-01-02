---
name: nz-primary-teacher-pay
description: "Look up New Zealand primary teachers’ annual base pay by trained teacher step in clause 3.2 of the 2026–28 Primary Teachers’ Collective Agreement. Shows dated NZD scales. Excludes secondary teachers, untrained staff, speech language therapists, allowances and individual placement."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Ministry of Education"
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
  thecolab.source_url: "https://www.education.govt.nz/education-professionals/schools-year-0-13/people-and-employment/primary-teachers-collective-and-individual-employment-agreements"
  thecolab.allowed_domains: "www.education.govt.nz,web-assets.education.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Primary teachers’ base salary

Read [the Ministry agreement page](https://www.education.govt.nz/education-professionals/schools-year-0-13/people-and-employment/primary-teachers-collective-and-individual-employment-agreements)
and [clause 3.2 on page 18](https://web-assets.education.govt.nz/s3fs-public/2026-08/Primary%20Teachers%27%20Collective%20Agreement%202026-2028.pdf#page=18).
Run from this directory. Use a trained teacher step from 1 to 10 or
omit it for the full table.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --step 10
```

- Quote each annual NZD base amount with its New Zealand effective date.
  The table includes a prior rate and a scheduled increase. Preserve the
  dates even when asked about only one step.
- These are the 2 April 2026 to 2 October 2028 agreement's published
  figures. `latest_data` is the variation date on the cover, 24 August
  2026. Cite the PDF, that date and the UTC retrieval time.
- Preserve the qualification notation. E marks entry and M maximum in
  clause 3.3. A null means a blank cell. Never infer an individual's
  step or entitlement. Excludes speech language therapists, untrained
  employees, allowances, tax and pro rata calculations.
- Report `returned` versus `total` steps. If `partial`, name all skipped
  steps as unknown. See [source notes](references/source-notes.md).

[Ministry copyright](https://www.education.govt.nz/copyright) applies.
Crown copyright © Ministry of Education. Ministry material is licensed
under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)
unless otherwise indicated. Non-commercial reuse only. Credit the
Ministry, link to the source and licence and identify changes. Fields
are selected and reformatted. Branding, imagery and third-party material
are excluded. See [legal and privacy](https://www.education.govt.nz/legal-and-privacy).
