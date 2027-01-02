---
name: nt-building-practitioners
description: "Check Northern Territory building practitioner records in Australia by company or surname, or registration number. Returns Board categories and status, with scope of works, active registration periods and conditions on detail records. No licence advice or contact details."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Northern Territory Building Practitioners Board"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.ntlis.nt.gov.au/building-practitioners/index.jsp"
  thecolab.allowed_domains: "www.ntlis.nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory building practitioners

Look up one company, surname or full registration in the [NT Building Practitioners Board register](https://www.ntlis.nt.gov.au/building-practitioners/index.jsp).
Use only where permitted. The [NT copyright and disclaimer](https://nt.gov.au/copyright-disclaimer-and-privacy)
restrict reproduction and reuse to permitted fair dealing for private study, research,
criticism or review, or express Creative Commons terms. No open licence was identified
for these records. Avoid redistribution and commercial reuse.

```bash
python3 skills/nt-building-practitioners/scripts/cli.py --name Sunbuild
python3 skills/nt-building-practitioners/scripts/cli.py --name Sunbuild --record 87554040 --json
python3 skills/nt-building-practitioners/scripts/cli.py --registration 11688CU --json
```

Searches include all statuses. A name of 3–100 characters returns possible
matches, including similar names and multiple categories. Narrow searches over
50 results. To see the dates, select one returned `record` with the same name
query or give the full registration number including its two-letter suffix.
Record IDs differ from registration numbers. A space or dash before the
two-letter suffix is accepted. Keep internal apostrophes in surnames.

Quote category, Board status, every active registration period, conditions
and the linked Board page. Dates use the Australia/Darwin calendar. Periods
can be historical or future. The register gives no verified record update date.
Include the UTC retrieval time. Missing values are unknown. Check the original
for related practitioners. Use `scope_of_works` as the Board's category
description only. No identity or fitness determination.

Report any skipped names and IDs from `meta.skipped_rows`. The search count
includes those rows. A verified zero succeeds and leaves registration unknown.
Invalid or ambiguous queries and unmatched record IDs exit 2, access blocks 4, connection failures 5 and changed, inconsistent
or incomplete results 6. Treat errors as unknown. [Source notes](references/source-notes.md)
