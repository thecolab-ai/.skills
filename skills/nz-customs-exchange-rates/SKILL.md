---
name: nz-customs-exchange-rates
description: "Look up New Zealand Customs exchange rates for imported goods by currency code and clearance date across the two published fortnights. Use for Customs rates in foreign currency per NZ dollar, including effective dates. Excludes bank quotes, historical archives and duty calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "New Zealand Customs Service"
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
  thecolab.source_url: "https://www.customs.govt.nz/business/import/customs-rates-of-exchange"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Customs exchange rates

Use the [Customs rates of exchange](https://www.customs.govt.nz/business/import/customs-rates-of-exchange)
for the date of electronic clearance. These are foreign currency units per NZD.

```bash
python3 skills/nz-customs-exchange-rates/scripts/cli.py rates --code USD
python3 skills/nz-customs-exchange-rates/scripts/cli.py rates --code JPY --on today --json
```

Omit `--code` for all currencies. Use `--on YYYY-MM-DD` for an inclusive
NZ date (Pacific/Auckland). Without a date both published fortnights appear.
Only the range containing today is marked current. Customs publishes rates
in advance, so the last column may be for a future period.

One public page, no paging. JSON preserves rate strings as printed.
`meta.latest_data` is the last covered day, `published` counts currency-period
pairs before filtering and `returned` counts matches. Retrieval time is UTC.
An unknown code or uncovered date fails. A stale table, missing values or
mismatch with the country selector fails the whole lookup. No conversions,
historical archive, duty estimates or advice.
See [source notes](references/source-notes.md) for parsing and date checks.

The trimmed fixture and results adapt Crown material. This work is based on
New Zealand Customs data which is licensed by New Zealand Customs Service for
re-use under the [Creative Commons Attribution 4.0 International licence](https://creativecommons.org/licenses/by/4.0/).
[Copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright)
excludes third-party material and restricts emblems.
[Terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use)
disclaim accuracy and liability. The service provides general information.
