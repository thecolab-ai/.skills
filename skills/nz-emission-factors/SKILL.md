---
name: nz-emission-factors
description: "Official New Zealand carbon emission factors from the Ministry for the Environment, looked up by activity: kg CO2-e per litre of petrol or diesel, per kWh of electricity by year, per dairy cow, sheep or kg of nitrogen fertiliser, per km driven or flown, per tonne-km of freight, per kg of waste, and refrigerants. Use when someone asks which factor to use or how much CO2 an activity emits per unit. Not a footprint calculator, and not for the Emissions Trading Scheme or product life-cycle claims."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Ministry for the Environment"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://measuringemissionsguide.environment.govt.nz/files_download.html"
  thecolab.allowed_domains: "measuringemissionsguide.environment.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ emission factors

Run `scripts/cli.py`. Add `--json` for full records with sources.

```bash
python3 scripts/cli.py search "regular petrol"
python3 scripts/cli.py search "dairy cattle"                       # three factors: digestion, manure, soils
python3 scripts/cli.py search "urea"                               # fertiliser, per kg of nitrogen
python3 scripts/cli.py search "electricity used 2025" --category purchased
python3 scripts/cli.py factor 520c3a4d-5ba0-45d7-85b5-8d10e0b25c96  # one factor by ID
python3 scripts/cli.py categories
```

## Reading the answer

- `total` is kilograms of CO2 equivalent for one unit of the activity. Always give the `unit`, the section and the version in `latest_data`.
- The total already includes the gases in `by_gas`. Never add them together.
- Names repeat. "Petrol" cars appear under both Travel and Freight Transport with different values. If several factors match, ask which activity the user means.
- Livestock factors are national averages per animal per year, in three sections. The guide says a real farm will differ.
- Nitrogen fertiliser is per kilogram of **nitrogen**. A kilogram of urea is not a kilogram of nitrogen.
- Air travel and freight come with and without radiative forcing. Say which one you used.
- A null value, or a gas left out of `by_gas`, means the source gives none. It is not zero.

This skill looks factors up. It does not work out a footprint, compare products or judge a claim. The guide says its factors are not appropriate for an emissions trading scheme, a life-cycle assessment or a product carbon footprint. For carbon stock tables used in the Emissions Trading Scheme, use the nz-forestry skill.

Terms: CC BY 4.0 unless indicated otherwise, crediting the Ministry for the Environment. See [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.
