---
name: nz-food-registration-fees
description: "Read New Zealand food business registration, renewal, verification and related fees in Whangārei, Horowhenua and Tasman. Includes published levy and extra time wording where listed. No business classification or total cost estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,manawatu-whanganui,tasman"
  thecolab.category: "government"
  thecolab.source_owner: "Whangārei, Horowhenua and Tasman District Councils"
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
  thecolab.source_url: "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Food-Premises-Fees"
  thecolab.allowed_domains: "www.wdc.govt.nz,www.horowhenua.govt.nz,www.tasman.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Food business fees

Read a council's published schedule before quoting food control plan or national programme fees. Give the council, link, July–June fee year in Pacific/Auckland (`latest_data`), UTC retrieval time and units. Prices are NZD including GST unless stated. Prices can change within a year and the latest revision date is unknown.

```bash
python3 scripts/cli.py whangarei
python3 scripts/cli.py horowhenua --json
python3 scripts/cli.py tasman --json
```

- **Whangārei** separates registration and verification for each programme. Preserve the time allowance, separate per-site levy and collection fee rows, footnote and hourly extras. The schedule also covers compliance and regrading.
- **Horowhenua** has one Food Act table. Include the travel qualification when relevant. A separate levy amount is unknown if absent.
- **Tasman** covers the Food Businesses section only. Preserve the extra time or site wording and both cancellation windows as printed. Separate enforcement charges and other premises are outside this lookup.

Keep each fee with its item and section conditions. Do not select a programme, add up a bill or assume an unlisted charge is zero. `meta.total` counts sections and `fee_rows` counts items. `paging_complete` covers the selected sections on a single page. Unexpected tables, unavailable pages and out-of-year schedules return errors. See [source notes](references/source-notes.md).

## Reuse

- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright) permits personal, informational, non-commercial use. Other copying or republication requires permission.
- [Horowhenua copyright](https://www.horowhenua.govt.nz/General-Pages/Disclaimer-and-Copyright) allows printing individual pages and downloading a single copy for personal, non-commercial use. Reproduce accurately, avoid misleading or derogatory use and acknowledge the source and council copyright.
- [Tasman terms](https://www.tasman.govt.nz/my-council/about-us/terms-and-conditions/website-terms-of-use) allow personal, non-commercial use with source and copyright acknowledged. Reproduce accurately and avoid derogatory or misleading use. Obtain written permission for other uses.
