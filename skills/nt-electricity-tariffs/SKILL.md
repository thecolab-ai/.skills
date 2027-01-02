---
name: nt-electricity-tariffs
description: "Look up Northern Territory, Australia residential and business electricity tariffs from Jacana Energy. Includes flat, time of use, prepayment, daily charges and solar feed-in rates with GST labels and conditions. No bill estimates or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Jacana Energy"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://jacanaenergy.com.au/residential/pricing"
  thecolab.allowed_domains: "jacanaenergy.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory electricity tariffs

Read one of Jacana Energy's two public pricing pages with `scripts/cli.py`.

```bash
python3 skills/nt-electricity-tariffs/scripts/cli.py residential --json
python3 skills/nt-electricity-tariffs/scripts/cli.py business --json
```

- [Residential](https://jacanaenergy.com.au/residential/pricing) includes
  Standard Residential, Time of Use, Prepayment and caravan park residents.
  Include the standard tariff threshold averaged over the billing period
  and the higher-usage rule. A dash for daily supply stays unknown.
- [Business](https://jacanaenergy.com.au/business/pricing) covers Standard,
  Time of Use, Large Use, high voltage and Public Benevolent Institutions.
  Keep consumption thresholds, meter rules and conditions with each result.
  The high voltage daily charge is in dollars in the condition text.
- Both include a separate solar feed-in table. Its effective dates are
  unknown. Keep the solar GST note and smart meter hours with the rates.
- Output is JSON, compact with `--json`. Supply is in Australian cents per
  day and usage in cents per kWh unless marked otherwise. Keep the printed
  ex GST and inc GST columns separate, even where figures appear inconsistent.
  Do not recalculate tax, estimate bills or decide which tariff applies.
- Use Darwin time (ACST, UTC+9:30 year-round) for tariff dates and hours.
  Retrieval is UTC. latest_data is the listed tariff period start.
  Excludes service fees, government and negotiated commercial rates.

## Source and reuse

[Jacana Energy's terms](https://jacanaenergy.com.au/terms-of-use) reserve
rights and require prior written consent to reproduce, distribute, adapt
or publish material unless permitted by law. No general commercial reuse
permission identified. Credit Jacana Energy and link the relevant page.
See [source notes](references/source-notes.md) for parsing and errors.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for live checks.
