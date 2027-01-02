---
name: nz-podiatrist-register
description: "Check a New Zealand podiatrist on the Podiatrists Board public register by surname or registration number. Returns the displayed practising status, qualifications, registration date, scopes and conditions. Excludes contact details, certificate expiry dates and advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Podiatrists Board"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://podiatristsboard.org.nz/search-register/"
  thecolab.allowed_domains: "podiatristsboard.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ podiatrist register

Check an individual in the [Podiatrists Board register](https://podiatristsboard.org.nz/search-register/).
Run from this skill directory. Use exact surname or registration number.

```bash
python3 scripts/cli.py --surname Lee --json
python3 scripts/cli.py --surname Smith
```

- Surnames ignore case, accents and apostrophes. Dashes and spaces match.
  To confirm one result, use `--number` with two digits, a dash and five digits.
  Copied dashes and spaces around the dash are accepted.
  A surname alone does not establish identity. Avoid bulk collection.
- Report the displayed practising status verbatim with the registration
  number, scopes and any conditions attached to each scope. An empty
  conditions list means the Board displays None. Unknown scope, qualifications
  or region are null. Keep dates in `qualifications` separate from registration
  dates. Never infer eligibility to practise, certificate
  dates or an unrestricted scope.
- Include the source URL and UTC retrieval time. Registration dates are
  historical calendar days with no time zone stated. `latest_data` is
  the newest registration date among matches. The Board describes a
  regularly updated copy with no stated revision date. Confirm current
  details with the Board.
- `total` counts all rows in the embedded table. `returned` counts exact
  matches. Paging is local to the page and the script checks all rows.
  If `meta.skipped_count` is present, report the partial result with
  `meta.skipped` (row positions and valid public numbers). A miss in an
  incomplete register or a changed layout exits 6. Invalid input and a
  miss in a verified register exit 2. A miss cannot establish registration
  status. Blocks exit 4 and network failures 5.

The Board cites sections 138(1) and 149 of the Health Practitioners
Competence Assurance Act 2003 on its [register page](https://podiatristsboard.org.nz/search-register/).
It states all rights reserved. No open licence or commercial reuse
permission was found. Do not republish the register. See
[source notes](references/source-notes.md).
