---
name: nsw-development-applications
description: "Look up development applications lodged with councils across New South Wales, Australia by council name and date range. Use for DA and PAN references, suburbs, reported costs, dwelling counts, development types and application status. Excludes private files, street addresses and complying development certificates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "NSW Department of Planning, Housing and Infrastructure"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://api.apps1.nsw.gov.au/eplanning/data/v0/OnlineDA"
  thecolab.allowed_domains: "api.apps1.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW development applications

Use `scripts/cli.py` from the skill folder. Filter by lodgement date, inclusive
at both ends, for up to 31 calendar days from January 2019 through Sydney today.
Omit the council for a statewide page. Use the portal's full name, for example
Council of the City of Sydney. A no-match error can mean a spelling difference,
no records or a reporting delay.

```bash
python3 scripts/cli.py --from 2026-12-01 --to 2026-12-02 --council 'Penrith City Council' --size 2
python3 scripts/cli.py --from 2025-11-03 --to 2025-11-03 --size 2 --page 2 --json
```

- Report the PAN, council reference, lodgement date and status as published.
  Determined alone does not tell you whether the DA was approved. Results can
  include modifications. Suburbs describe application sites. The CLI omits
  street addresses, lot details and coordinates.
- Council participation became mandatory on 1 July 2021. Earlier records may
  be missing. Recent lodgements and status changes may take time to appear.
  Costs are reported Australian dollars. Missing values are unknown.
- Dates are NSW calendar dates. The source supplies no offset for
  DateLastUpdated. Keep it as supplied. Retrieval time is UTC.
- One page per call. Keep `--size` (1–100, default 20) and filters fixed and
  use `meta.next_page` with `--page` from page 1 until null. Report page and
  total_count. Check for shifting counts and duplicate PANs across pages.

[Data.NSW lists Online DA Data API](https://data.nsw.gov.au/data/dataset/online-da-data-api)
under Creative Commons Attribution. Credit NSW Department of Planning, Housing
and Infrastructure and indicate filtering and field selection.

See `references/source-notes.md` for field and paging details.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live probe.
