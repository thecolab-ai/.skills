---
name: au-amaysim
description: "Look up amaysim Australia prepaid SIM-only and data-only plans, renewal days, AUD prices, GB, speed caps, call inclusions and promotional terms. No account, coverage or checkout checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "amaysim Mobile Pty Ltd"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.amaysim.com.au/sim-plans"
  thecolab.allowed_domains: "www.amaysim.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# amaysim Australia prepaid plans

Read the [SIM plan cards](https://www.amaysim.com.au/sim-plans) without
an account. Omit filters for all listed cards. Filter by exact renewal
days or use `--kind mobile` for talk and text or `--kind data` for data only.
The filter also accepts `--kind "data-only"`.

```bash
python3 skills/au-amaysim/scripts/cli.py --kind mobile --days 28
python3 skills/au-amaysim/scripts/cli.py --kind data --json
python3 skills/au-amaysim/scripts/cli.py --days 365 --json
```

- Quote ongoing AUD and GB **per renewal**. A 28-day renewal differs from
  a calendar month. Mbps is a speed cap. Coverage and actual speed are unknown.
- Show advertised AUD and GB with their separate price and data durations.
  Null duration means that value matches the ongoing amount. Include the
  offer and activation conditions and page-wide eligibility restrictions.
  `activate_by` records an explicit activation date. Give `plan_url` and
  `summary_url` where linked. Summary links can cover a group of plans.
  End dates may lack a year or zone. Never infer that an offer is still valid.
- Include the URL, retrieval time, total and returned count.
  `latest_data` dates the general conditions text in UTC. The price update
  date is unknown. This single page excludes pay-as-you-go details, account
  offers and checkout prices. Report partial coverage and skipped plan
  IDs with their card positions. The total includes skipped plans and
  counts repeated IDs once. Unmatched filters and unverifiable pages fail.

© amaysim Mobile Pty Ltd. All rights reserved. See the [terms and policies](https://www.amaysim.com.au/terms-policies)
and [copyright policy](https://www.amaysim.com.au/content/dam/amaysim/documents/terms-conditions/amaysim-Copyright-Policy.pdf).
No open reuse licence is stated. The plans are for personal use in Australia.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for a live check. `scripts/provenance.py`
formats machine output.
