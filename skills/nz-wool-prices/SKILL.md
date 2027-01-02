---
name: nz-wool-prices
description: "Look up Wools of New Zealand national auction prices by wool type and grade, the previous sale and the Strong Wool Indicator (SWI) for the current sale season. Includes missing price cells. No individual lots or grower quotes."
license: MIT
compatibility: "Requires Python 3.10+, Pacific/Auckland zone data and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Wools of New Zealand"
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
  thecolab.source_url: "https://woolsnz.com/growers"
  thecolab.allowed_domains: "woolsnz.com,docs.google.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ wool auction prices

Run from this directory. Use `prices` for the published grade table or `season` for the July–June Strong Wool Indicator series.

```bash
python3 scripts/cli.py prices --query "crossbred fleece"
python3 scripts/cli.py prices --query "XBD lambs" --json
python3 scripts/cli.py season --json
```

- Omit `--query` to see all grades. Each search word must occur somewhere in the section, micron range, type or grade/length. Matching ignores case and treats an en dash like a hyphen. A missing match exits 2.
- Give both sale codes and dates (New Zealand local calendar dates) from `meta.latest` and `meta.previous`. The indicator is NZ cents/kg clean. The price columns are NZ cents/kg, current then previous, on the publisher's NZD COF basis. Preserve the grade and dimensions. Blank or NA prices return null, meaning unknown.
- The Prices tab has no separate date. Report that limitation alongside grade prices. Sale dates come from the Sale and Season tabs. Updates to separate tabs may lag. These are market indications for the sale, with no individual lot or farmgate quotes.
- `meta.latest_data` is the latest sale date, `retrieved_at` is UTC and `total` counts matches across `before_filter` rows. The skill rejects sales over 42 days old and inconsistent sale details.

Credit [Wools of New Zealand](https://woolsnz.com/growers). The growers page states no open reuse licence for the market figures. Its [privacy policy](https://woolsnz.com/privacy-policy) covers personal information. Check permission for redistribution. See [source notes](references/source-notes.md) for workbook details and limits.
