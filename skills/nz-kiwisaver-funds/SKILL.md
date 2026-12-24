---
name: nz-kiwisaver-funds
description: "Search New Zealand KiwiSaver funds by scheme or keyword and look up a fund’s published annual fees on NZD 40,000, five-year returns after fees and tax, and risk indicator from Sorted Smart Investor. No personalised fees, projections, rankings or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "finance"
  thecolab.source_owner: "Office of the Retirement Commissioner (Sorted Smart Investor)"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.smartinvestor.sorted.org.nz/kiwisaver-and-managed-funds/"
  thecolab.allowed_domains: "www.smartinvestor.sorted.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# KiwiSaver funds

Use [Sorted Smart Investor](https://www.smartinvestor.sorted.org.nz/kiwisaver-and-managed-funds/)
to identify a scheme and fund, then read the fund page. Run one request
at a time and leave at least five seconds between requests, per
[robots.txt](https://www.smartinvestor.sorted.org.nz/robots.txt).

```bash
python3 skills/nz-kiwisaver-funds/scripts/cli.py search Simplicity --json
python3 skills/nz-kiwisaver-funds/scripts/cli.py search growth --page 2 --json
python3 skills/nz-kiwisaver-funds/scripts/cli.py fund SCH10736/OFR10757/FND697
python3 skills/nz-kiwisaver-funds/scripts/cli.py fund SCH10736/OFR10757/FND43096 --json
```

- Search uses Sorted's keyword matching, which may include related funds.
  Check the scheme, fund name and category. Use the complete `id` from
  search, since funds can share names. The index has no publication date.
  Repeat with `--page` set to `meta.next_page` until null. `total` is the
  source count and `returned` counts this response only. A null category
  means Sorted has not supplied one. Never infer it from the fund name.
  If `meta.partial` is true, report the skipped count and identify the
  affected cards from `meta.skipped_cards`. Every occurrence of a fund ID
  repeated on the same page is withheld.
- Quote both annual fee figures with their example balance of NZD 40,000.
  The dollar amount comes directly from the combined fees row. Individual
  fees can differ. The risk indicator uses a 1–7 scale.
- Quote the five-year **average annual** return with the NZ period end.
  It is historical, after fees and tax at a 28% prescribed investor rate.
  A null return means no five-year figure was available. Never substitute
  the category average. No forecasts, recommendations or personal calculations.
- `meta.latest_data` is the return period end only. It is omitted if
  Sorted supplies neither a five-year return nor its period end. Fees and risk have no
  separate as-of date. Cite the fund link, UTC retrieval time and any
  relevant provider qualifications from the linked page.

© Office of the Retirement Commissioner. Its [copyright terms](https://retirement.govt.nz/copyright/)
require source permissions for material from other public sector sites,
disclaim accuracy and liability, and prohibit implying endorsement. No
general open licence is stated. See [source notes](references/source-notes.md).
