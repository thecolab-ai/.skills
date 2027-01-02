---
name: au-livestock-indicators
description: "Look up daily Australian cattle and sheep indicators from MLA, including EYCI, feeder steers, trade lamb and mutton, overall or by saleyard. Returns the published price unit, indicator date and head count. Excludes individual sales, quotes and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Meat & Livestock Australia Limited"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "1h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://api-mlastatistics.mla.com.au/indicator"
  thecolab.allowed_domains: "api-mlastatistics.mla.com.au, www.mla.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian livestock indicators

Run from the skill folder. Look up one National Livestock Reporting
Service (NLRS) indicator overall or at one saleyard.

```sh
python3 scripts/cli.py EYCI --json
python3 scripts/cli.py "trade lamb" --saleyard Hamilton --date 2026-12-16
python3 scripts/cli.py "online lamb" --date 2026-12-22 --json
```

- Use an indicator ID, a unique part of its name or EYCI, WYCI or NYCI.
  Use an exact yard code or unique name fragment for `--saleyard`.
  Matching ignores case, accents, quotes and dash styles. Plurals such as
  “feeder steers” also work. `nrmr_desc` is the yard directory's region
  when supplied. See the [indicators](https://api-mlastatistics.mla.com.au/indicator)
  and [saleyards](https://api-mlastatistics.mla.com.au/saleyard).
- Include the scope, saleyard if selected, indicator name, date, value
  and head count. Retain the source unit. `c/kg cwt` means Australian
  cents per kg carcase weight, `c/kg lwt` uses live weight and `$/head`
  is AUD per animal. JSON carries the price as a decimal string.
- The default selects the latest observation in the 14 days through
  yesterday, AEST (UTC+10). `--date YYYY-MM-DD` requests only that
  calendar day. `meta.total` counts observations examined. Each lookup
  returns one row when available. Missing days don't establish zero activity.
- Report any `meta.skipped` and `meta.skipped_rows`. With incomplete
  coverage the result is the latest verifiable observation and a newer
  observation may be missing.
- Values and head counts can repeat on consecutive dates. Avoid summing
  counts or presenting them as sales that day. Include the exact report
  URL, UTC retrieval time, any age flag and the source credit.

Reproduced courtesy of Meat & Livestock Australia Limited – www.mla.com.au

The [MLA data terms](https://www.mla.com.au/general/Terms-and-conditions/data-and-information/)
allow use including commercial use with attribution. Retain the credit
above and any copyright notices. No misleading use or paid resale where
MLA data is the sole information supplied. See [source notes](references/source-notes.md).

A verified empty price report exits 0 with `results: []`. Unreadable data still exits 6.
