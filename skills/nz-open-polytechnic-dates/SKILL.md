---
name: nz-open-polytechnic-dates
description: "Look up Open Polytechnic of New Zealand withdrawal deadlines with and without a refund and course end dates by start date and duration in weeks. Excludes micro-credentials, application dates, enrolment and refund eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Open Polytechnic of New Zealand"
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
  thecolab.source_url: "https://www.openpolytechnic.ac.nz/study-with-us/how-to-apply/course-start-end-and-withdrawal-dates/"
  thecolab.allowed_domains: "www.openpolytechnic.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Open Polytechnic withdrawal dates

Read the [published calendar](https://www.openpolytechnic.ac.nz/study-with-us/how-to-apply/course-start-end-and-withdrawal-dates/)
for a course start date or start month. Run from this skill folder.

```bash
python3 scripts/cli.py --start 2027-01-11 --weeks 12
python3 scripts/cli.py --start 2027-06 --weeks 33 --json
```

- **Exclude micro-credentials.** Their own overview pages govern withdrawals.
  This calendar gives no course codes, application deadlines, refund amounts
  or eligibility decisions.
- Use the exact start and duration in weeks from the course offering.
  Omit `--weeks` to see every listed duration for the date or month.
  Keep each combination separate. Never infer a deadline from another row.
- Report both last withdrawal dates and the course end, in NZ calendar dates.
  Flag past dates. No cutoff hour is supplied. Include the number matched,
  source and UTC retrieval time. Dates may change.
- All commands accept `--json`. A missing combination or error means
  deadlines are unknown. A month without verifiable rows exits 6. For other
  months, report verified rows with the partial calendar notice. Include
  the count and names of skipped rows. Conflicting deadlines are unknown.
  A lookup without a verified match on a damaged calendar exits 6.
  See [source notes](references/source-notes.md).

Credit Open Polytechnic of New Zealand. Its [copyright statement](https://www.openpolytechnic.ac.nz/about-us/about-open-polytechnic/disclaimer-and-copyright-statement/)
refers to the Copyright Act 1994, including fair dealing, and any specific
page permissions. Other uses including commercial use require permission.
Third-party material has separate rights.
