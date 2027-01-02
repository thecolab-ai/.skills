---
name: au-age-pension
description: "Read Australian Age Pension maximum fortnightly rates before tax from Services Australia. Includes single, couple each, couple combined and apart due to ill health, with supplements and transitional rates. No entitlement or means testing."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Services Australia"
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
  thecolab.source_url: "https://www.servicesaustralia.gov.au/how-much-age-pension-you-can-get?context=22526"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Age Pension rates

Use Python 3.10+ with Australia/Sydney time zone data and network access.
Run from the skill folder. Allow at least 10 seconds between requests to
Services Australia as specified by robots.txt.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --schedule normal --category combined
```

Omit filters for both tables. Use `--schedule normal` or
`--schedule transitional`. Choose a `--category` of `single`, `each`
(couple each), `combined` (couple combined) or `apart` (couple apart due
to ill health). Both filters work with `--json`.

Report the schedule, full heading, components and published total in AUD
per fortnight before tax. These are maximum amounts. Individual payments
depend on circumstances including income and assets. Keep the transitional
note with that schedule. Do not infer eligibility or add supplements.

Include the [Services Australia page](https://www.servicesaustralia.gov.au/how-much-age-pension-you-can-get?context=22526),
its update date (`meta.latest_data`), UTC retrieval time and returned and
total column counts. The update date records page revision. Rates are
adjusted on 20 March and 20 September.

Credit Services Australia, © Commonwealth of Australia. The [copyright
terms](https://www.servicesaustralia.gov.au/copyright?context=22) apply
CC BY 4.0 except where noted, excluding the Coat of Arms, logo, protected
names and symbols, Commonwealth trade marks, images and third-party material.
Data and fixtures are extracts with filtering and reformatting.
See [source notes](references/source-notes.md) for checks.
