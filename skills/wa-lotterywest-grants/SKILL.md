---
name: wa-lotterywest-grants
description: "Search Lotterywest approved community grants in Western Australia by organisation, region or project keyword. Returns listed dates, purposes and amounts. Community information only, excludes application rounds and official reporting."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "government"
  thecolab.source_owner: "Lotterywest"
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
  thecolab.source_url: "https://www.lotterywest.wa.gov.au/grants/grant-recipients"
  thecolab.allowed_domains: "www.lotterywest.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Lotterywest community grant recipients

Search the [grant recipients table](https://www.lotterywest.wa.gov.au/grants/grant-recipients)
from this directory. Omit filters to list all published approvals in the table.

```bash
python3 scripts/cli.py --search "North Beach Toy Library"
python3 scripts/cli.py --region Pilbara --json
python3 scripts/cli.py --json
```

- **General community information only.** Lotterywest says the table
  should not be used as an official reporting record. It describes the
  last year, but on verification the newest approval was over three
  months old. Quote the actual readable date range, UTC retrieval time,
  source URL and any stale warning. No claims of complete annual coverage.
- Match a substring of the organisation or purpose and optionally an
  exact region. Both ignore case, accents, apostrophes and dash style. Region matches include shared locations.
  Keep all locations together. Statewide is a separate label.
- Return the organisation, purpose, listed date (WA calendar, AWST),
  location and `amount_aud` as printed in AUD. No payment confirmation,
  application rounds or official totals. Preserve each grant separately.
- Give `returned` versus `total` across all pages. If `partial`, report
  `skipped_count` and `skipped_rows` (one-based table positions).
  No match in a fully read table exits 2, or 6 when rows were skipped.
  An empty published table exits 0. Current funding is then unknown.

© Lotterywest. All rights reserved. See the [site notice](https://www.lotterywest.wa.gov.au/grants/grant-recipients)
and [governance and legal information](https://www.lotterywest.wa.gov.au/legal/governance-and-legal-information).
No open licence identified. Check permission for republication or commercial
use. MIT covers the code. See [source notes](references/source-notes.md).
