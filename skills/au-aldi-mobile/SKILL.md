---
name: au-aldi-mobile
description: "Look up ALDI Mobile Australia 30-day prepaid Mobile and Family plans by price, including shared services, base and bonus data, expiry, speed caps, international calling destinations, eSIM, Auto Recharge availability and rollover terms. Excludes data-only, long-life, PAYG, coverage and account checks."
license: MIT
compatibility: "Requires Python 3.10+, IANA time zone data for Australia/Sydney and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "ALDI Mobile (MEDION Australia Pty Ltd)"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.aldimobile.com.au/collections/mobile-plans"
  thecolab.allowed_domains: "www.aldimobile.com.au,m3.aldimobile.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ALDI Mobile prepaid plans

Fetch the 30-day Mobile and Family cards in the Australian
[plan directory](https://www.aldimobile.com.au/collections/mobile-plans).
Use the whole advertised AUD price to select a plan. Quoted prices
such as `'$28'` or `'AUD 28.00'` also work.

```bash
python3 skills/au-aldi-mobile/scripts/cli.py --json
python3 skills/au-aldi-mobile/scripts/cli.py --price 118
python3 skills/au-aldi-mobile/scripts/cli.py --price 28 --json
```

- Report source, UTC retrieval time, matching and total counts. Name any
  unverified plans from `meta.skipped` and give `meta.skipped_count`.
  Auto Recharge means available on the plan. Account settings are unknown. The page
  update date is unknown. A speed cap is a maximum in Mbps. Actual speed
  depends on device, location, coverage and congestion.
- Keep base GB and any bonus GB separate. Null bonus means none shown.
  Include the relevant `meta.rollover` conditions, activation period,
  eligible recharges and warning from `meta.double_data`. Use Sydney
  dates (AEST/AEDT assumed). Outside the window, do not claim a current
  offer. No account or eligibility checks.
- Family allowances are shared. Quote the maximum service count. Keep
  standard domestic calls and SMS separate from MMS and international use.
  In `meta.international_destinations`, the limited count includes
  `limited_calls_sms` and `limited_landline_only`. The latter covers
  landline calls only. These are calls from Australia. If the lists
  are unavailable, report only the counts. Use the linked Critical Information Summary
  for definitions, destinations, charges and exclusions. Personal use in
  Australia only. Excludes data-only, long-life and PAYG plans, purchases,
  recharges and coverage checks.

© ALDI Mobile/MEDION. All rights reserved. The
[Website and Mobile App Policy](https://m3.aldimobile.com.au/docs/website_policy.pdf)
requires users to be at least 16 and prohibits commercial use of site
materials without express written consent.
See [service terms](https://www.aldimobile.com.au/pages/legals).

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for fixture and live checks.
`scripts/provenance.py` formats results.

The m3.aldimobile.com.au robots.txt returned HTTP 403. The skill links to its summaries without fetching them.
