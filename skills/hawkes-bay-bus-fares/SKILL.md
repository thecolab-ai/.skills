---
name: hawkes-bay-bus-fares
description: "Check goBay bus fares for Hawke’s Bay, New Zealand, including Napier, Hastings, EIT, Clive and Flaxmere. Returns one-zone and two-zone cash and Bee Card prices, concession wording, banners and transfer limits. No journey pricing, eligibility decisions, timetables or payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "hawkes-bay"
  thecolab.category: "transport"
  thecolab.source_owner: "Hawke's Bay Regional Council"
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
  thecolab.source_url: "https://www.gobay.co.nz/information/tickets-and-fares"
  thecolab.allowed_domains: "www.gobay.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hawke’s Bay goBay fares

Read the [goBay fare page](https://www.gobay.co.nz/information/tickets-and-fares)
from this directory. Filter by one or two zones or by a case-insensitive
substring of the passenger type. Age brackets are optional and “super gold”
matches SuperGold. Omit both filters to see all standard rows.

```bash
python3 scripts/cli.py --passenger Youth
python3 scripts/cli.py --zones 2 --json
```

- Report any site banners with the standard prices. Preserve the exact
  route, direction and date wording. A banner edit timestamp has no stated
  offset and does not establish a travel date. Promotions may have expired.
- Give both cash and Bee Card amounts in NZD, passenger label, zone count,
  effective date (`latest_data`), UTC retrieval and source. Times are local
  to Pacific/Auckland. The old “Fares until” tables are excluded.
- Keep the conditions with the rows. Include the Clive and EIT boundary
  text, transfer limits, SuperGold hours and default charge for missed
  tag-off. The age bands overlap at 5 and 18 and “under 5” differs from
  “0-5”. Leave eligibility unresolved. Never calculate an itinerary fare.
- Report matches out of the readable rows on the single page. If `partial`
  is true, give `skipped_count` and the zone, row and label from `skipped`.
  No journey planning,
  individual account lookup, transactions or eligibility checks.

The [footer disclaimer](https://www.gobay.co.nz/information/tickets-and-fares)
reserves copyright to Hawke’s Bay Regional Council and external providers
unless otherwise stated and disclaims liability for inaccuracies.
No general reuse licence found.

See [source notes](references/source-notes.md). JSON uses
`scripts/provenance.py`. Use `scripts/test_contract.py` offline and
`scripts/smoke_test.py` live.
