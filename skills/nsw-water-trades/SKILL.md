---
name: nsw-water-trades
description: "Look up New South Wales, Australia monthly water trade prices, volumes, shares and counts in regulated river systems including Murray, Lachlan and Murrumbidgee. Returns published trading zones and commercial VWAP for allocations or entitlements. Excludes individual deals, live offers and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "farming"
  thecolab.source_owner: "WaterNSW"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "12h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://waterinsights.waternsw.com.au/api/water-source/v2"
  thecolab.allowed_domains: "waterinsights.waternsw.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW water trading by month

Run from the skill folder. Select one regulated river and a calendar
month. Omit the month for the previous calendar month in Sydney.

```sh
python3 scripts/cli.py Murray --json
python3 scripts/cli.py Murray --month 2026-11 --zone 11 --market allocation
python3 scripts/cli.py Murrumbidgee --month 2026-11 --market entitlement --json
```

- Use a unique part of a regulated source name or the numeric source
  ID. For example, specify Upper Namoi or Lower Namoi. Optionally select
  `--market allocation` or `entitlement` and an exact `--zone` code
  (e.g. 10, 11, LR1) or full zone label such as “11 – Below Barmah Choke”.
  Names and labels ignore accents, case, quote and dash variants.
- Report each market, category and published zone separately. Allocation
  trades use megalitres and AUD/ML. Entitlements use shares and AUD/share.
  `vwap_aud` is the commercial volume-weighted average price as a decimal
  string. Quote the price unit, commercial quantity and commercial trade
  count together. A null zone means no zone label was supplied.
- Keep the commercial figures separate from `zero_dollar_trades`,
  `zero_dollar_volume`, `irrigation_trades` and `irrigation_volume`
  when the source reports them. Allocation volumes use ML. The feed
  gives no unit for additional entitlement volumes. Null means unknown.
  If a row has `invalid_fields`, report the warning in `meta.note`.
  The affected additional figures are unknown. Commercial data remains usable.
  Missing rows or prices cannot establish zero trade. All matching rows
  arrive together. `meta.total` counts rows before filtering.
- Include the month, source URL and UTC retrieval time. Flag a current
  month as partial. No publication timestamp or finality indicator is
  supplied, even for older months.

Some cloud connections receive intermittent HTTP 502 or 504 errors.
If a lookup fails this way, try from a home connection.

Always include © State of New South Wales through WaterNSW.
[Copyright](https://www.waternsw.com.au/copyright) permits reuse with
this notice. Permission is required for modifying a document, charging
above cost for access or including material in advertising or a product
for sale. Third-party material is excluded. See the [disclaimer](https://www.waternsw.com.au/disclaimer)
and [source notes](references/source-notes.md).

HTTP 204 for the requested source and month means no trades listed.
Trading activity remains unknown. An empty category beside readable
categories or an unreadable record marks coverage partial. Report the
note and any `meta.skipped_count` and `meta.skipped` with matches.
A miss on partial data, a blank HTTP 200, a response containing only
empty arrays or a mismatched destination exits 6.
