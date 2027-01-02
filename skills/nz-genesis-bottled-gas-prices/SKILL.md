---
name: nz-genesis-bottled-gas-prices
description: "Genesis Energy bottled gas (LPG) prices in New Zealand: what a 45kg gas bottle refill costs, the monthly bottle rental, urgent delivery, lost cylinder, reconnection, late payment and card fees, and the PowerHome credit per bottle. Published household list prices including GST. No piped gas or electricity rates, 9kg swaps, delivery times, bills, account data or other LPG suppliers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "utilities"
  thecolab.source_owner: "Genesis Energy Limited"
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
  thecolab.source_url: "https://www.genesisenergy.co.nz/for-home/products/bottled-gas/plans-pricing"
  thecolab.allowed_domains: "www.genesisenergy.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Genesis bottled gas prices

Read what Genesis Energy publishes for 45kg household LPG bottles: the
[price table](https://www.genesisenergy.co.nz/for-home/products/bottled-gas/plans-pricing) and the gas part of its
[special fees](https://www.genesisenergy.co.nz/terms/special-fees).

```bash
python3 skills/nz-genesis-bottled-gas-prices/scripts/cli.py prices
python3 skills/nz-genesis-bottled-gas-prices/scripts/cli.py prices --json
python3 skills/nz-genesis-bottled-gas-prices/scripts/cli.py fees --match delivery
python3 skills/nz-genesis-bottled-gas-prices/scripts/cli.py fees --json
```

- `prices` gives the refill price, the rental and any credit offer on the page.
- `fees` gives the gas and LPG service fees. `--match` keeps the fees whose name or section holds those words.

## Reporting

- Amounts are New Zealand dollars including GST, unless `gst` says otherwise.
- The rental is one monthly price for **two** 45kg bottles. Do not call it a price per bottle.
- The refill price is for each bottle ordered.
- A "conditional credit" is an offer with rules. Give its `conditions` and do not take it off the refill price.
- Urgent delivery applies outside the scheduled delivery days and may not be possible. Say so with the fee.
- `fees` covers piped gas too. Meter fees do not concern bottles. Look at `section`.
- When `amount_nzd` is null, use `charge_printed`. "Quoted" means that Genesis gives a price when asked.
- Read `notes` for the date. Genesis gives no start date for the refill and rental prices, only the day the table was
  last edited. The fee list prints its own start date.
- If `partial` is true, name what is in `skipped`.
- These are public list prices. A customer's own plan or a business contract can differ.

Conditions are in the [LPG terms](https://www.genesisenergy.co.nz/terms/lpg-terms) and
[PowerHome plan terms](https://www.genesisenergy.co.nz/terms/powerhome-plan-terms). No licence for reuse was found, so
credit Genesis and link to the page.

For other suppliers use `canterbury-lpg4u` or `canterbury-kiwigas`.

Exit codes: 2 bad input, 4 blocked or rate limited, 5 network failure, 6 the source changed.

`scripts/source.py` reads the pages and `scripts/provenance.py` builds the output. `scripts/test_contract.py` runs offline
with `scripts/offline.py`. `scripts/smoke_test.py` also checks the live pages. See
[source notes](references/source-notes.md).
