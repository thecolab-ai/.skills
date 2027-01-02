---
name: nz-teacher-aide-pay
description: "Look up New Zealand teacher aide hourly pay by work matrix grade and step in the 2026–28 Support Staff in Schools’ Collective Agreement. Printed base rates only. No placement, pay calculation or entitlement advice."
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
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.education.govt.nz/education-professionals/schools-year-0-13/people-and-employment/support-staff-schools-collective-and-individual-employment-agreements"
  thecolab.allowed_domains: "www.education.govt.nz,web-assets.education.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Teacher aide pay in New Zealand schools

Use the [Ministry of Education agreement page](https://www.education.govt.nz/education-professionals/schools-year-0-13/people-and-employment/support-staff-schools-collective-and-individual-employment-agreements)
for context. This reads clause 3A.4.3 of the Support Staff in Schools’
Collective Agreement dated 24 March 2026 to 23 June 2028. It fetches
that edition each time. It does not check for replacements or variations.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --grade B-C --step 6 --json
python3 scripts/cli.py --grade D
```

- Run from this directory. Use the printed grade A, B-C or D. Specify a
  grade to filter by step. B-C is one combined scale. Do not assign a
  grade, starting step, progression date or coverage to any person.
- Give all three effective dates with the grade, step and hourly NZD
  amounts. The first column is a historical comparison. A column can
  be future-dated. These are NZ calendar dates (Pacific/Auckland).
  Clause 3A.4.2 allows higher agreed rates. Actual pay is unknown.
  No annual salary, allowances or conversion for different working hours.
- Report returned and total steps, agreement term, linked PDF pages 23
  and 71 and UTC retrieval time. The complete file is one download.
  Use `--json` with any command. Invalid filters exit 2, access limits 4,
  network errors 5 and changed or unverified documents 6.

Crown copyright © Ministry of Education. The [Ministry copyright page](https://www.education.govt.nz/copyright)
specifies [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)
unless otherwise stated. For non-commercial use, credit the Ministry,
link the source and licence and note the extraction and reformatting.
Third-party material is excluded. See [source notes](references/source-notes.md).

The Ministry asset host returned HTTP 403 for robots.txt, so its crawler rules are unknown.
