---
name: nsw-disaster-declarations
description: "New South Wales, Australia natural disaster declarations by financial year, council area (LGA) text or Australian Government reference number (AGRN). Lists disaster names, affected areas and published assistance measures. Excludes eligibility and live alerts."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney zoneinfo and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW Reconstruction Authority"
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
  thecolab.source_url: "https://www.nsw.gov.au/departments-and-agencies/nsw-reconstruction-authority/recovery/natural-disaster-declarations"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW natural disaster declarations

Read one [NSW Reconstruction Authority financial year](https://www.nsw.gov.au/departments-and-agencies/nsw-reconstruction-authority/recovery/natural-disaster-declarations) at a time.
Report the selected year and page update date. Entries can cover events that
began in another financial year. This is a record of published declarations.
It cannot establish whether a grant is open, a person qualifies, or a location is safe.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --year 2026-27 --lga Inverell --json
python3 scripts/cli.py --year 2025-26 --agrn 1278 --json
```

- Defaults to the current July–June financial year in Australia/Sydney. Supports 2025-26 onward, through the current year, subject to publication and the same table format.
- Choose one filter. `--lga` is a case-insensitive substring in the full Local Government Area cell. Check the returned text for partial matches. `--agrn` takes the exact reference digits.
- Keep the entire `assistance_lines` list with its headings and LGA text. Dollar amounts are AUD. Do not assign individual programmes to specific places or infer entitlement.
- JSON includes `results` and `meta`. The table total precedes filtering. Returned is the matching row count. The page has no pagination. `latest_data` is the NSW page update date and retrieval time is UTC.
- No matches, missing pages, blocked requests, empty or changed tables produce nonzero errors. A missing row does not rule out declarations in other years or unpublished changes.

© State of New South Wales. For current information go to [www.nsw.gov.au](https://www.nsw.gov.au).
[NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright)
licenses material under CC BY 4.0 except logos, state symbols, third-party material
and separately marked content. Table text is reformatted. See [source notes](references/source-notes.md).
