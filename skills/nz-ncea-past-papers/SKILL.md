---
name: nz-ncea-past-papers
description: "Find New Zealand NCEA past exam papers, resource booklets, exemplars, marking schedules and reports by standard number and year. Public NZQA document links only. No answers, grades or portal access."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "New Zealand Qualifications Authority"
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
  thecolab.source_url: "https://www.nzqa.govt.nz/ncea/assessment/view-detailed.do?standardNumber=91098"
  thecolab.allowed_domains: "www.nzqa.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NCEA past papers and marking schedules

Find publicly listed NZQA resources by five-digit achievement standard
number. Use the number without an AS prefix. For standard status and
replacements, use `nzqa-qualifications`.

```sh
python3 skills/nz-ncea-past-papers/scripts/cli.py 91098 --json
python3 skills/nz-ncea-past-papers/scripts/cli.py 91098 --year 2026 --kind exams
python3 skills/nz-ncea-past-papers/scripts/cli.py 91947 --year 2025 --kind exams --json
python3 skills/nz-ncea-past-papers/scripts/cli.py 91164 --kind schedules --year 2025 --json
```

- Omit filters for all assessment files on the standard's page. The
  standard itself and combined download are excluded. Filter by label
  year and/or NZQA folder. `exams` includes question, answer and resource
  booklets, listening audio, transcripts and te reo Māori papers. Other folders are `schedules`,
  `reports`, `exemplars`, `specifications` and `pep` (performance profiles).
- Cite NZQA, the standard, exact label including opportunity or grade,
  year, published size, document link, index URL and UTC retrieval time.
  The page update date is unknown. Specifications can refer to a future
  year. Historical resources may refer to a different assessment format.
- The [public index](https://www.nzqa.govt.nz/ncea/assessment/search.do?level=02&query=english&view=exams)
  warns of copyright redactions. Links are unverified at lookup time.
  No document downloads, portal access or assessment advice.

[NZQA copyright](https://www2.nzqa.govt.nz/about-this-site/copyright/)
permits citation and reference. General CC BY 4.0 terms have exceptions.
Other uses of restricted materials require NZQA permission. Commercial
use of examination materials incurs fees. See [source notes](references/source-notes.md).
