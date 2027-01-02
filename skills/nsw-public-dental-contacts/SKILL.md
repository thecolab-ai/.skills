---
name: nsw-public-dental-contacts
description: "Look up public dental service phone numbers and local health districts by suburb or postcode in New South Wales, Australia. Includes adult and child lines where separate. Excludes eligibility, appointments, private dentists and clinical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "health"
  thecolab.source_owner: "NSW Health"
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
  thecolab.source_url: "https://www.health.nsw.gov.au/oralhealth/Pages/call-centre-search.aspx"
  thecolab.allowed_domains: "www.health.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW public dental contacts

Use the [NSW Health oral health contact centre search](https://www.health.nsw.gov.au/oralhealth/Pages/call-centre-search.aspx)
and its [spreadsheet](https://www.health.nsw.gov.au/oralhealth/Documents/contact-centre.csv).
Run from this skill folder. Some cloud servers receive HTTP 403. Use a home
connection if blocked.

```bash
python3 scripts/cli.py --suburb Springfield
python3 scripts/cli.py --postcode 2000 --suburb Sydney --json
```

Supply an exact suburb (case insensitive), a four-digit postcode, or both
to narrow the results. Matching happens locally. Leading Mt or Mt. matches
Mount, and Saint or St. matches St. Accents and apostrophes are ignored,
and dashes match spaces. Preserve repeated entries,
different districts within one postcode, and adult and child labels as
published. These are service contacts, not direct clinic numbers.

Quote the page date (`meta.page_date`, NSW local calendar), the UTC retrieval
time and the source. **Current numbers are unverified.** The page can be years
old and the CSV has no independent effective date. Give all matches out of
the source total. One file, no paging. If partial, report skipped rows and
treat absent matches as unknown. Exit 2 means invalid input or no match in a populated file,
3 missing time zone data, 4 blocked, 5 unavailable and 6 unverifiable data.
See [source notes](references/source-notes.md) for coverage limits.

[NSW Health copyright](https://www.health.nsw.gov.au/pages/copyright.aspx)
states CC BY 4.0 for NSW Health material except marks, third-party and
specially licensed content. It also requests a permission form for uses
beyond personal, in-house or non-commercial purposes. Retain the attribution
and identify filtering or trimming, including for the test extracts.

© State of New South Wales NSW Ministry of Health. For current information go to www.health.nsw.gov.au.

NSW Health’s robots.txt excludes layout resources and an unrelated program page, leaving this directory path open.

A header-only contact file fails verification with exit 6. Coverage remains unknown.
