---
name: act-heavy-vehicle-fees
description: "Find ACT, Australia heavy vehicle registration fees by vehicle class, axle description, input tax credit schedule and insurer. Read published term amounts and motor fee components. No tax entitlement, insurance advice, calculation or transaction."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "transport"
  thecolab.source_owner: "Access Canberra © Australian Capital Territory"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/heavy-vehicle-registration-fees"
  thecolab.allowed_domains: "www.accesscanberra.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT heavy vehicle registration fees

Run from the skill folder. Each lookup reads the [Access Canberra fee schedule](https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/heavy-vehicle-registration-fees) once. Leave at least 20 seconds between requests per [robots.txt](https://www.accesscanberra.act.gov.au/robots.txt).

```bash
python3 scripts/cli.py truck --credit 0 --search 'type 1 with 2 axles'
python3 scripts/cli.py prime-mover --credit 100 --search NRMA --json
python3 scripts/cli.py truck --credit 0 --components --search APIA --json
python3 scripts/cli.py dolly --json
```

- For `truck`, `prime-mover` and `combination` specify the requested input tax credit schedule with `--credit 0` or `--credit 100`. If unspecified ask which schedule to read. Keep the vehicle definition, axle description and insurance provider with each total.
- For heavy trailers use `dolly` (converter or low loader), `dog`, `lead-middle`, `pig` or `semi`. Omit `--credit`.
- For motor schedules, use `--components` to read only the government, roads, regulatory and insurance breakdown. Identify the component table and item when quoting it. The government table includes a subtotal. Keep these amounts separate from registration totals.
- Optional `--search` matches a substring in the table or item label, ignoring case, accents, quote style and dash style. Axle and axles match each other. `--json` returns results and metadata including partial coverage, skipped rows, source, Canberra as-at date and UTC retrieval time.
- Quote the published AUD amount for the requested 3, 6 or 12 months. Disclose repeated provider amounts and any partial result. Some six-month truck totals repeat across insurers despite differing components. Do not recalculate, choose a vehicle class, infer entitlements or treat these as a binding quote.
- Requires Australia/Sydney time zone data. Access may intermittently return HTTP 403. No fees are confirmed on failure. See [source notes](references/source-notes.md).

Credit Access Canberra, © Australian Capital Territory, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Copyright and disclaimer](https://www.accesscanberra.act.gov.au/copyright-and-disclaimer) excludes third-party material, some branding and separately licensed content. Fee tables selected, whitespace normalised and repeat flags added.

A search without a match exits 2 on a complete schedule or 6 if skipped rows could match.
