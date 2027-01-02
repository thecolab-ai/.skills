---
name: nz-pie-tax-rates
description: "Read New Zealand prescribed investor rates (PIR), income thresholds and conditions for multi-rate portfolio investment entities (PIEs), including KiwiSaver and notified foreign investors. No personal rate selection, tax calculation or retirement scheme contribution tax."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Parliamentary Counsel Office"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.legislation.govt.nz/act/public/2007/97/en/latest/sections/DLM2918738/"
  thecolab.allowed_domains: "www.legislation.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Prescribed investor rates

Read both PIE tables from the latest [Income Tax Act 2007, Schedule 6](https://www.legislation.govt.nz/act/public/2007/97/en/latest/sections/DLM2918738/).
NZ Legislation can return empty pages on cloud servers. Use a home connection.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --table 1 --json
python3 scripts/cli.py --table 1B --json
```

Table 1 gives the conditions for investors in multi-rate PIEs. Preserve
each condition in full, including the income years, both NZD thresholds
where shown, exclusions and references to other rows. Table 1 row 7B
has a variable rate (`rate_percent` is null). Follow its reference to
table 1B, which distinguishes kinds of income attributed to notified
foreign investors in foreign investment variable-rate PIEs.

JSON includes the original rate per dollar and its percentage equivalent.
A published zero is distinct from a variable or missing rate. Cite the
clause URL, Act version date (`meta.latest_data`, New Zealand calendar)
and retrieval time (UTC). Report any partial coverage and named skipped
rows. This lookup cannot choose a PIR, calculate tax, determine residence
or cover historic versions or retirement scheme contribution tax.

[PCO copyright](https://www.legislation.govt.nz/copyright/) states that
New Zealand legislation has no copyright. Separate rights can apply to
material incorporated by reference. Other site content is generally Crown
copyright CC BY. Attribute the source and preserve context.
[Terms](https://www.legislation.govt.nz/terms-of-use/) explain the status
of website aids. See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for fixtures and one live request.
