---
name: act-school-terms
description: "Check Canberra public school term dates in the Australian Capital Territory (ACT) for 2026–2030. Returns teacher and student-free days, starts for new and continuing students and term ends. Excludes private schools, college exam dates and individual school changes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "education"
  thecolab.source_owner: "ACT Government"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.act.gov.au/__data/assets/word_doc/0006/2827590/ACT-public-school-term-dates-2026-30-web-print-friendly.docx"
  thecolab.allowed_domains: "www.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT public school terms

The [ACT robots.txt](https://www.act.gov.au/robots.txt) sets `Crawl-delay: 20` for general crawlers. Wait at least 20 seconds between requests to www.act.gov.au, including separate runs.

Read the ACT Government’s [2026–2030 calendar](https://www.act.gov.au/__data/assets/word_doc/0006/2827590/ACT-public-school-term-dates-2026-30-web-print-friendly.docx) for Canberra public schools. The [term dates page](https://www.act.gov.au/living-in-the-act/public-holidays-school-terms-and-daylight-saving) explains who starts on the new student day.

```bash
python3 skills/act-school-terms/scripts/cli.py 2027
python3 skills/act-school-terms/scripts/cli.py 2028 --term 2 --json
```

- Supply a year from 2026 to 2030. Optionally select term 1, 2, 3 or 4. Each result includes the teacher commencement day (student-free), student starts and term end. Dates are local to Canberra (Australia/Sydney).
- Distinguish new from continuing students in term 1. New students include all Kindergarten, Year 7 and Year 11 students, including those transitioning within the school, and anyone starting at that school for the first time. Later terms give one student start for both groups.
- Report the calendar year, source link, file modification and retrieval timestamps (UTC). The document date is file metadata. This is the five-year publication and cannot confirm individual attendance arrangements, college exam dates, holidays, closures or local changes.
- Unsupported years or terms exit 2. Access errors and outages exit 4 or 5. Unverifiable calendars or selections exit 6. Warnings name skipped terms. See [source notes](references/source-notes.md).

Include the following attribution and licence link when sharing these dates. © Australian Capital Territory. Reformatted under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). [ACT copyright terms](https://www.act.gov.au/copyright) exclude third-party material and separately restricted content.
