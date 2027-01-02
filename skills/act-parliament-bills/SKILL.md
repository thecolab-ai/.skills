---
name: act-parliament-bills
description: "Search the Australian Capital Territory Legislative Assembly Bills List by title for bills before the Assembly, passed, referred to committees, negatived or withdrawn. Includes listed dates and Act numbers. Excludes legal advice and commencement checks."
license: MIT
compatibility: "Requires Python 3.10+, Canberra time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "government"
  thecolab.source_owner: "ACT Legislative Assembly"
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
  thecolab.source_url: "https://www.parliament.act.gov.au/parliamentary-business/in-the-chamber/bills/bills_list"
  thecolab.allowed_domains: "www.parliament.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT Legislative Assembly Bills List

Run from the repository root. Read the Eleventh Assembly index and its
linked Word report. Allow at least 20 seconds between requests under
[robots.txt](https://www.parliament.act.gov.au/robots.txt). The command
waits between the index and report. Also space successive runs.
Cloud requests sometimes return HTTP 403. Try a home connection.

```bash
python3 skills/act-parliament-bills/scripts/cli.py --json
python3 skills/act-parliament-bills/scripts/cli.py --search bail
```

Search ignores case and matches any part of the printed bill title.
Report each matching section separately. A committee inquiry can appear
alongside a passed or pending entry. Totals count rows, not distinct bills.
Quote the report number, date, URL, UTC retrieval time, listed dates in
Canberra (AEST or AEDT), markers and any footnotes.

The report key uses PMB for Private Members, AB for Assembly Business,
an asterisk for amendments, ++ for Committee Inquiry and LR for
Legislation Register. Blank cells are unknown. Give every warning,
including register dates later than the report date. This is a dated
snapshot. Do not infer commencement, current law or a later outcome.

Report matching and total rows and any skips by section and position.
A missing title exits 2 or 6 if skipped rows leave coverage uncertain.
See [source notes](references/source-notes.md).

Credit © ACT Legislative Assembly. Its
[reuse policy](https://www.parliament.act.gov.au/function/footer/reuse-policy)
allows sharing unaltered Assembly material with attribution for
non-commercial purposes under [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/).
Third-party material and branding may have separate restrictions.
Link to the original for redistribution.
