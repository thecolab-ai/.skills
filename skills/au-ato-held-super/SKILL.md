---
name: au-ato-held-super
description: "Find Australian Taxation Office national counts and balances of ATO-held unclaimed super money (USM) and super holding accounts (SHA) by category and financial year end, including matched and unmatched USM. No personal searches, claims or fund-held lost super."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Taxation Office"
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
  thecolab.source_url: "https://www.ato.gov.au/about-ato/research-and-statistics/in-detail/super-statistics/super-accounts-data/super-data-lost-unclaimed-multiple-accounts-and-consolidations/ato-held-super-usm-and-sha"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ATO-held super by category

Use the Australian Taxation Office's [ATO-held super tables 3a, 3b, 3c and 3e](https://www.ato.gov.au/about-ato/research-and-statistics/in-detail/super-statistics/super-accounts-data/super-data-lost-unclaimed-multiple-accounts-and-consolidations/ato-held-super-usm-and-sha)
to look up national unclaimed super money (USM) and super holding accounts
(SHA). Some requests from Europe and New Zealand returned HTTP 403.
Use Python 3.10+ with Sydney time zone data. If blocked, try an Australian connection.

```bash
python3 skills/au-ato-held-super/scripts/cli.py 2026
python3 skills/au-ato-held-super/scripts/cli.py 2024 --json
python3 skills/au-ato-held-super/scripts/cli.py latest --matching --json
```

- Supply the year ending **30 June**, a consecutive range such as
  `2025–26`, or `latest` for the newest published year. The ATO lists four years.
- The default reads nine categories and the published total from 3a and 3b.
  Use `--matching` for matched and unmatched USM from 3c and 3e.
  This separate breakdown excludes SHA. Do not combine it with the category rows.
  No personal account lookups, claims or gender breakdowns.
- If `partial` is true, give `skipped_count` and the names in `skipped`.
  Treat missing figures as unknown and never reconstruct a total.
- Report `accounts_thousands` in thousands of accounts and
  `value_aud_millions` in millions of Australian dollars. Keep the published
  totals separate from the categories. Rounding can affect the sums.
  Accounts include both matched and unmatched holdings.
- Cite the financial year end, URL, table numbers, ATO page update date
  (`latest_data`) and UTC retrieval time. Preserve `warning` when present.
  In 2024, table 3a's account total differs from the
  [overview's table 1a](https://www.ato.gov.au/about-ato/research-and-statistics/in-detail/super-statistics/super-accounts-data/super-data-lost-unclaimed-multiple-accounts-and-consolidations/total-lost-fund-held-and-ato-held-super). This lookup reports 3a.
- Invalid or absent years exit 2, missing Sydney time zone data 3,
  blocked access or rate limits 4, network failures 5 and changed
  tables 6. See [source notes](references/source-notes.md).

© Australian Taxation Office for the Commonwealth of Australia.
The [copyright notice](https://www.ato.gov.au/about-ato/research-and-statistics/in-detail/super-statistics/super-accounts-data/super-data-lost-unclaimed-multiple-accounts-and-consolidations/ato-held-super-usm-and-sha) permits copying, adaptation,
modification, transmission and distribution without suggesting endorsement
by the ATO or Commonwealth.
