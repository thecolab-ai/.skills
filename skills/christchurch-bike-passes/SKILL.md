---
name: christchurch-bike-passes
description: "Look up Christchurch Adventure Park bike lift passes, age bands, family and chaperone rates, annual or fortnightly memberships and bike hire prices in New Zealand. No bookings, lift status or total cost estimates."
license: MIT
compatibility: "Requires Python 3.10+ with Pacific/Auckland zone data and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Christchurch Adventure Park"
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
  thecolab.source_url: "https://christchurchadventurepark.com/bike"
  thecolab.allowed_domains: "christchurchadventurepark.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Adventure Park riding and hire prices

Read the [riding pass and hire tables](https://christchurchadventurepark.com/bike)
from this directory. Search matches part of the item name, ignoring case.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search Chaperone
python3 scripts/cli.py --search "Annual Membership" --json
```

- Give the full item details, rider column and NZD price including GST.
  Keep family and chaperone prices per pass. Include extra youth charges,
  package contents, time units and any published fortnightly totals.
- Quote both the rider label and applicable `meta.conditions`. For example,
  the table says adult 18+ while the terms list ages 18 to 64 and separate
  senior and student rules. Avoid deciding eligibility.
- Always report a row's `warning`. The [Chaperone Pass page](https://christchurchadventurepark.com/experiences/families-at-the-park/chaperone-pass)
  and main table can disagree. Quote both figures with their URLs and
  report the current charge as unknown on a conflict or failed check.
- Cite the source URL and UTC retrieval time. No price update date is given.
  Preserve season dates in Pacific/Auckland. No bookings, rental availability,
  lessons, workshop fees, park status or cost calculations.
- One list page. Report `returned` of `total` rows, `partial` and named
  `skipped` items including any failed linked price check. Exit 2 means
  invalid input or no match, 4 blocked or rate limited, 5 network failure
  and 6 unverifiable source.

[Park terms](https://christchurchadventurepark.com/terms-and-conditions)
say prices can change without notice. Commercial photography requires
permission. No open licence for the price data was identified. Check
reuse rights with the park. See [source notes](references/source-notes.md).
