---
name: nz-fibre-wholesale-prices
description: "Wholesale list prices that New Zealand's regulated fibre networks (Chorus, Enable, Northpower Fibre, Tuatahi First Fibre) charge internet providers for each product: monthly and connection charges in dollars for Home Fibre 500, Hyperfibre, small business, school, dark fibre and handover services, by month since January 2022, and the months in which a price changed. Commerce Commission disclosures. Use for 'what does Chorus charge providers for Home Fibre 500', 'when did the wholesale price of small business fibre go up', 'Enable dark fibre price'. Not retail broadband plans, what a household pays, discounts and incentives, or whether an address can get fibre."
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
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/fibre/regulated-fibre-provider-performance-and-data/information-disclosed-by-fibre-providers/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ fibre wholesale prices

What Chorus, Enable, Northpower Fibre and Tuatahi First Fibre charge internet providers for fibre products, from their
disclosures to the Commerce Commission. No key. Standard library only.

```bash
python3 skills/nz-fibre-wholesale-prices/scripts/cli.py prices --product "Home Fibre 500"
python3 skills/nz-fibre-wholesale-prices/scripts/cli.py prices --network Chorus --product home --json
python3 skills/nz-fibre-wholesale-prices/scripts/cli.py prices --network Northpower
python3 skills/nz-fibre-wholesale-prices/scripts/cli.py prices --product hyperfibre --month 2024-06
python3 skills/nz-fibre-wholesale-prices/scripts/cli.py history --network Enable --product DFAS
python3 skills/nz-fibre-wholesale-prices/scripts/cli.py history --network Chorus --product "fibre max" --json
```

`--product` finds names, service descriptions and types that hold every word given. Each network has its own names, and
Chorus has renamed products: `prices --network Chorus --month YYYY-MM` lists what was on sale then. `--layer 1` is the fibre
line itself (such as `DFAS`, dark fibre), `--layer 2` the service on it.

## Reading the answer

- **Wholesale, not retail.** This is what the network charges an internet provider before discounts and incentives. A household
  pays its provider something else. The file does not say whether prices include GST.
- **These are not today's prices.** The networks' figures stop at different months. In release 2026.07.1 Chorus runs to December 2025, Enable to
  June 2025, Northpower and Tuatahi to March 2025. Give `month` with every price; `meta.newest_month_by_network` has them.
- `monthly_charge` is per month, `connection_charge` is once. Both are NZ dollars. Zero is a published zero. `null` means no dollar figure:
  look at `price_note`, which has the source's words, such as "POA" or "Refer to Appendix A".
- `areas`: Chorus files its main area apart from the towns where Enable, Northpower or Tuatahi built the local network and
  Chorus also has fibre.
- `active_incentive` says a discount or incentive was on offer that month. The amount is not returned.
- `history` gives the first and last month of each price. A row that starts in 2022-01 may be older: the data starts there.
- Some products appear twice in one month with different prices and no reason given. All are returned with a warning.
- `meta.complete` is false when a record could not be read or `--limit` cut the list. `meta.warnings` says why.

## Limits

- Speeds in names are download then upload in Mbps, or as the network writes them. CIR is the guaranteed part.
- Not for retail plans, or for whether an address can get fibre. Average revenue per connection, incentive amounts and availability by exchange are in the same file but not returned.
- For faults, downtime and coverage use `nz-fibre-performance`; for measured speeds `nz-measured-broadband`.
- [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission and the network.

Exit codes: 2 unknown product, network or month, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
