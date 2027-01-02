---
name: nz-heartland-rates
description: "Look up Heartland Bank New Zealand savings and deposit interest rates for private non-commercial use. Includes call accounts, Notice Saver, Term Deposit maturities, payment frequencies and Term PIE availability. Excludes everyday accounts, lending, personalised quotes and calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Heartland Bank"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.heartland.co.nz/savings-and-deposits/interest-rates"
  thecolab.allowed_domains: "www.heartland.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Heartland Bank NZ deposit rates

Use [Heartland's public rates](https://www.heartland.co.nz/savings-and-deposits/interest-rates)
for personal, non-commercial lookups only. The bank retains copyright.
Its [terms of use](https://www.heartland.co.nz/website-terms-of-use)
prohibit changing the information or copying or displaying it for
redistribution to third parties without written permission.

Some cloud requests receive HTTP 403. Run the lookup from a New Zealand
home connection if access is refused.

```bash
python3 skills/nz-heartland-rates/scripts/cli.py savings --json
python3 skills/nz-heartland-rates/scripts/cli.py terms
```

- `savings` returns the call and notice account tables including Cash PIE.
  Rates are variable. Preserve the interest terms.
- `terms` returns all term deposit maturities. Quote the frequency note
  and NZD limits with the rates. Check the Term PIE availability column
  separately for each term. The standard deposit monthly payment option
  has conditions. No comparison, calculations or product recommendations.
- Both commands accept `--json`. Use the source's annual units, NZ as-at
  date (`meta.latest_data`) and UTC retrieval timestamp. Rates can change
  without notice. Everyday accounts and overdraft rates are outside scope.
  `meta.total` counts all rows in the selected tables on a single page.

See [source notes](references/source-notes.md) for parsing and freshness.
