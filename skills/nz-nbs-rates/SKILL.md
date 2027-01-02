---
name: nz-nbs-rates
description: "Read New Zealand Nelson Building Society (NBS) home loan rates by LVR, term investments, Call and Target savings, business and commercial lending rates and their conditions. Excludes fees and personalised quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Nelson Building Society"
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
  thecolab.source_url: "https://www.nbs.co.nz/interest-rates-and-fees"
  thecolab.allowed_domains: "www.nbs.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nelson Building Society interest rates

Read the named tables on the [NBS rates page](https://www.nbs.co.nz/interest-rates-and-fees).

```bash
python3 scripts/cli.py home
python3 scripts/cli.py terms --json
python3 scripts/cli.py savings --json
python3 scripts/cli.py business --json
```

All commands accept `--json`. Results group annual percentage rates by
table. Report the conditions with the rate, the table date in New Zealand,
the URL and UTC retrieval time. Rates can change without notice. If partial,
report the skipped count, tables and rate labels.

- For mortgages, preserve the lender's equity and loan-to-value (LVR)
  wording. Leave unlisted endpoints unresolved.
- Keep Business and Commercial separate. Always include the published
  “from” qualifier. For both lending commands, quote both effective dates
  for starred variable rates. An existing client's current rate may be
  unknown before the later date.
- For term investments include the compounding and early withdrawal rules.
  Minimum investment is unknown here.
- Savings covers Call and Target only. Give each rate's effective date.
  If marked over 90 days old, say current applicability is unknown.
- This is a published rate lookup only. Leave suitability, eligibility,
  repayments and personalised pricing to the lender.
- © NBS. All rights reserved. [NBS terms and conditions](https://www.nbs.co.nz/about/important-documents-and-disclosures/terms-and-conditions)
  cover its products. No open licence or commercial reuse grant identified.
  Credit NBS and check permission before reuse. See [source notes](references/source-notes.md).
