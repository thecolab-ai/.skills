---
name: nz-school-cohort-entry
description: "Look up New Zealand primary school cohort entry dates for new entrants by year and term, including mid-term starts and the Term 1 opening range. No individual school dates, child eligibility or enrolment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education"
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
  thecolab.source_url: "https://www.education.govt.nz/education-professionals/schools-year-0-13/enrolment/how-change-cohort-entry-new-entrants-primary-school"
  thecolab.allowed_domains: "www.education.govt.nz,web-assets.education.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# School cohort entry in New Zealand

Use for the two new entrant start points in each term at schools using
formal cohort entry. Run from this directory. All commands support `--json`.

```bash
python3 scripts/cli.py 2027
python3 scripts/cli.py 2028 --term 2 --json
python3 scripts/cli.py 2026 --term 1
```

- Give the year, term, start of term and mid-term entry date together.
  Term 1 begins on the school's opening day within the published range.
  Keep both limits. ISO dates use the table year where the source omits it.
  These are NZ calendar dates (Pacific/Auckland).
- School policies and individual dates remain unknown. No school search,
  child eligibility check or enrolment. For ordinary holidays and term
  ends use `school-terms-nz`.
- Include the Ministry document URL, index update date and UTC retrieval
  time. The document revision date is unknown. Identify historical years.
  State the number returned out of all terms in the selected year and any
  partial results with skipped terms. The table is unpaged.
- Invalid arguments or unlisted years exit 2, access limits 4, network
  failures 5 and unverifiable dates or layout 6.

Crown copyright © Ministry of Education. The [Ministry copyright page](https://www.education.govt.nz/copyright)
specifies [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)
unless otherwise stated. Non-commercial reuse only. Attribute the Ministry,
link the source and licence and note extraction and date formatting.
See [source notes](references/source-notes.md).
