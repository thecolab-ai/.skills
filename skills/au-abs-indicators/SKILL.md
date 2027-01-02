---
name: au-abs-indicators
description: "Read Australia's ABS Key economic indicators snapshot for GDP, CPI, wages, unemployment, population, trade, construction and lending. Use for national figures, reference periods, published changes and release links. The snapshot can lag individual releases. No historical series, state breakdown or forecasts."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Bureau of Statistics"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/key-indicators"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABS economic indicators

Read the [Australian Bureau of Statistics national snapshot](https://www.abs.gov.au/statistics/economy/key-indicators)
from the library root with Python 3.10+ and Australia/Sydney time zone data.
Each invocation reads one public page without login or paging.

```bash
python3 skills/au-abs-indicators/scripts/cli.py indicators --json
python3 skills/au-abs-indicators/scripts/cli.py indicators --match cpi --json
python3 skills/au-abs-indicators/scripts/cli.py indicators --match unemployment
```

- Omit `--match` for all topics. It matches case-insensitive substrings of the
  topic or indicator. CPI and WPI expand to consumer and wage price index.
- Quote the row's `period`, adjustment label, `value` and `unit` together.
  The ABS page defaults to seasonally adjusted unless stated otherwise.
  Periods are Australian calendar months or quarters. `'000` means thousands,
  `$m` and `$b` mean millions and billions of Australian dollars.
- Preserve change strings. `pts` denotes points and `%` denotes percent.
  An index level is distinct from its change. Some changes lack unit labels.
  Check the row's `release_url` before assigning units. Keep `na` (unavailable),
  `np` (unpublished) and dots (inapplicable or unavailable) distinct from zero.
- This page can lag or retain old series. Always state the period and carry
  through warnings. Never assume a figure is current on the retrieval date.
  In JSON, `meta.latest_data` is the most recent period among the matches.
  `total` counts matches and `snapshot_total` counts all indicators.
  `retrieved_at` is UTC. See [source notes](references/source-notes.md) for
  checks and error codes.

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these ABS data under CC BY 4.0. Attribute the Australian Bureau of
Statistics, link the source and licence and identify changes. Exceptions
include third-party content, microdata, trademarks, logos and the Coat of Arms.
The fixture is a trimmed extract of ABS Key economic indicators retrieved
23 December 2026, with presentation attributes removed.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixture
checks and one live probe from this skill's directory.
