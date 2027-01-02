---
name: au-rba-rates
description: "Look up Australia's daily RBA cash rate target and interbank overnight cash rate (AONIA), or indicative AUD exchange rates including NZD, EUR, GBP and JPY. Use for the latest published observation or an exact date in RBA F1 or F11.1. Excludes USD, retail quotes, forecasts and conversions."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Reserve Bank of Australia daily rates

Run from the library root with Python 3.10+ and Australia/Sydney time zone data.
Each command reads one [RBA statistical table](https://www.rba.gov.au/statistics/tables/)
as CSV. No key, login, cache or paging.

```bash
python3 skills/au-rba-rates/scripts/cli.py cash --json
python3 skills/au-rba-rates/scripts/cli.py fx NZD --json
python3 skills/au-rba-rates/scripts/cli.py fx JPY --date 2026-12-21
```

- `cash` returns the F1 policy target and actual interbank overnight cash rate
  for the same day, in per cent per annum. Use the observation date when quoting
  either. F1 can end with an index alone. The rates may lag a
  [policy decision](https://www.rba.gov.au/statistics/cash-rate/).
- `fx CODE` reads F11.1 in units of foreign currency **per 1 AUD**.
  Supported codes are CAD CHF CNY EUR GBP HKD IDR INR JPY KRW MYR NZD PGK
  PHP SGD THB TWD VND. Only series credited to the RBA are selected.
  The RBA [cautions against regulatory or commercial reliance](https://www.rba.gov.au/statistics/frequency/exchange-rates.html).
- Both accept `--date YYYY-MM-DD` (exact Sydney observation date, including
  daylight saving). Without it, use the latest published value. Coverage
  depends on the current file and series. Weekends, NSW holidays and currency
  gaps can have no observation. Never substitute a nearby date.
- `--json` returns one row with decimal strings preserving source precision.
  `meta.latest_data` is the latest available observation for the selection,
  even on historical queries. `publication_date` dates the file and
  `retrieved_at` is UTC. Preserve any `note` and the attribution.
  Missing dates or unsupported codes exit 2, missing zone data 3, blocks or
  rate limits 4, network failures 5 and invalid tables 6. Files with a future
  publication or publication/latest observation over seven calendar days old
  are rejected.

See [source notes](references/source-notes.md) for series IDs and file layout.

## Reuse and verification

[Copyright and Disclaimer Notice, sections 2–5 and 7](https://www.rba.gov.au/copyright/)
applies to the data separately from the code licence. Attribute as
`Source: RBA [year]`. Personal and commercial use are subject to the RBA's
conditions and disclaimers. Do not imply endorsement, misattribute, use
unlawfully or exploit improperly. If charging for access, tell customers the
RBA publishes the data free. Third-party material requires separate permission.
The RBA does not administer its other financial data as a benchmark.

Source: RBA 2026. Fixtures retain selected rows and RBA columns from the
23 December publications. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for fixture checks and live probes from this folder.
