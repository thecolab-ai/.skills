---
name: nz-water-charge-benchmarks
description: "Compare average yearly household water and wastewater charges between New Zealand districts: the Commerce Commission's estimate for 66 city and district councils, the charge as a share of median household income, whether water is charged as a fixed rate or by volume, who supplies it now and which water company is expected to take over. Use for 'what do people pay for water in Ashburton', 'which council has the dearest water', 'is water metered in Hamilton', 'who will run water in Napier after the reforms'. Estimates for 2026/27, not a bill for one address and not council tariffs per cubic metre. Not for water quality, outages or restrictions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Commerce Commission"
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
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/water-wai/water-sector-performance-and-data/initial-observations-on-pricing-in-the-water-sector/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ water charge benchmarks

The Commerce Commission's estimate of the average yearly household charge for water supply and
wastewater in 66 council areas, with who supplies it and how it is charged. No key. Standard library only.

```bash
python3 skills/nz-water-charge-benchmarks/scripts/cli.py charges Ashburton Auckland Whanganui
python3 skills/nz-water-charge-benchmarks/scripts/cli.py charges "Palmerston North" --json
python3 skills/nz-water-charge-benchmarks/scripts/cli.py charges --sort dearest --limit 10
python3 skills/nz-water-charge-benchmarks/scripts/cli.py charges --supplier "Tiaki Wai"
python3 skills/nz-water-charge-benchmarks/scripts/cli.py charges --class rural --sort cheapest
python3 skills/nz-water-charge-benchmarks/scripts/cli.py versions
```

## Reading the answer

- **It is an estimate**, mostly from the councils' Water Services Delivery Plans, for the year in `meta.charge_year`. It
  is one average for drinking water and wastewater together, not a bill and not a tariff. The source does not
  say whether GST is included.
- **`same_estimate_as`**: some councils that plan a joint water company all carry one figure, such as $1,641 for
  Palmerston North, Horowhenua and Rangitīkei. Say so; it may differ from what each council charges now.
- `charge_percent_of_median_income` is the published share of the district's median household income. For Napier,
  Hastings and Central Hawke's Bay that share also counts stormwater, so do not compare it with the others.
  `meta.income_share_source` has the Commission's wording.
- `supplier_now` is for the year in `meta.charge_year`. `supplier_expected` is who is expected to take over; plans can change.
- `how_charged` is the general method: "Predominately fixed charges", "Volumetric charges" (metered use), or fixed with
  a charge for use above an allowance. It covers water supply only.
- "Dearest" and "cheapest" only order the published estimates. Methods differ, so small gaps mean little.
- `meta.latest_data` is the date of the workbook version. A warning appears once the charge year has ended.

## Limits

- By council area. A town or suburb is refused with the list. The Chatham Islands are not in the source.
- For Auckland's actual prices use `auckland-water-charges`. For drinking-water supplies and their safety use
  `drinking-water-register-nz`.
- The Commission calls these initial observations. It has not said how often they will be updated.
- [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission.

Exit codes: 2 unknown district, supplier or class, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
