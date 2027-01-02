---
name: nsw-teacher-pay
description: "Look up New South Wales public school teacher salary steps in Australia, including listed lead teacher and principal salaries and daily casual teaching rates. Excludes private schools, allowances, progression decisions and take-home pay."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "jobs"
  thecolab.source_owner: "NSW Department of Education"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://education.nsw.gov.au/teach-nsw/jobs-and-employment/salary-of-a-teacher"
  thecolab.allowed_domains: "education.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New South Wales public school teacher pay

Read [Teach NSW’s salary guide](https://education.nsw.gov.au/teach-nsw/jobs-and-employment/salary-of-a-teacher)
from this directory.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --role "Step 4" --json
python3 scripts/cli.py --role "casual"
```

Search by a case-insensitive substring of the published role label.
Short forms include `principal P5`, `casual 1` through `casual 3`, and
`casual graduate` or `graduate casual` for the guide's stated starting
daily rate. Use `graduate` for the annual graduate steps. Omit
`--role` for both tables. Quote the full label and AUD amount with its
basis. Temporary and permanent salaries are annual. Casual rates are
daily and include a loading for sick leave and holiday pay. Keep the
accreditation note with those rates.

The page covers selected roles. The [2024 award](https://education.nsw.gov.au/content/dam/main-education/industrial-relations/media/documents/awards/Teachers_Award_2024.pdf)
specifies Connected Communities for the Executive Principal entry.
Do not infer a person’s step, progression, entitlement or total package.

`latest_data` is the page modification date in New South Wales.
`casual_year` comes from the daily rate introduction. The page omits
exact pay-period dates. Report the source, UTC retrieval time, any stale
warning, returned and total counts and any skipped roles. A partial lookup
covers only the verified rows. See [source notes](references/source-notes.md).

Credit **© State of New South Wales (Department of Education), 2023.**
The [department copyright statement](https://education.nsw.gov.au/rights-and-accountability/copyright)
permits commercial use under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
except logos, trademark-protected material and third-party material
reproduced with permission. The lookup filters and reformats prices.

Education NSW robots.txt excludes /search, which this lookup does not use.

A search with no readable match and skipped rows exits 6 because a skipped row could match.
