---
name: nz-lines-companies
description: "How reliable and how profitable each of NZ's 29 electricity lines companies is, from Commerce Commission disclosures: minutes without power and number of power cuts per customer a year, causes, worst feeders, past outages on a street's feeder, revenue, profit, return and customer numbers, 2015 to 2026. Use for 'how often does the power go out with Top Energy compared with Northpower', 'why was my feeder cut off last year', 'what return does Vector make'. Past years only; for a power cut now use nz-utility-outages or nz-electricity."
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
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/electricity-lines/electricity-distributor-performance-and-data/information-disclosed-by-electricity-distributors/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ lines companies

What the 29 electricity lines companies disclosed to the Commerce Commission:
reliability, individual past power cuts, worst feeders and finances. No key.
Standard library only.

```bash
python3 skills/nz-lines-companies/scripts/cli.py compare "Top Energy" Northpower --from 2022
python3 skills/nz-lines-companies/scripts/cli.py reliability --year 2026
python3 skills/nz-lines-companies/scripts/cli.py reliability --company Aurora --by-cause --json
python3 skills/nz-lines-companies/scripts/cli.py finances --company Vector --from 2022 --json
python3 skills/nz-lines-companies/scripts/cli.py interruptions --company "Top Energy" --location Kaeo --type unplanned
python3 skills/nz-lines-companies/scripts/cli.py interruptions --company Powerco --cause Vegetation --sort largest --limit 10
python3 skills/nz-lines-companies/scripts/cli.py worst-feeders --company Northpower
```

## Reading the answer

- **Years end on 31 March.** 2026 means April 2025 to March 2026. Results run
  from 2015; individual interruptions and worst feeders cover 2025 and 2026.
- A null is a figure the source leaves blank, not zero. `meta.warnings` counts them for
  interruptions and feeders, and `meta.complete` is then false. `--sort largest` lists
  interruptions of unknown size last and warns that any of them could be the largest.
  For yearly results it names each one and says
  whether the other causes add up to the published total without it.
- `minutes_without_power` (SAIDI) and `power_cuts_per_customer` (SAIFI) are
  averages over all customers. Nobody gets exactly that. Planned work is
  included; use `unplanned_minutes` for faults. It is the sum of the published
  causes. `meta.warnings` gives both figures when they differ from the published
  total, and it is null when they differ by more than 1%.
- One storm can dominate a year: The Power Company shows 2,485 unplanned minutes
  in 2026. Use `--from` to show several years before calling a company worse.
- `interruptions` lists high-voltage events only. A fault that took out a few
  houses on a low-voltage line is not there. An empty answer does not prove there
  was no power cut.
- Each `interruptions` result is one interruption, `interruption_id` in the source. Many
  have a record for each feeder, or for each group of customers switched back on, and the
  figures are the sum of `records`. A customer cut off twice counts twice.
- With `--feeder` or another filter, the figures cover the matching records only.
  `meta.partly_matching` says when that leaves some out, and
  `whole_interruption_customer_minutes` is the total for all of them.
- `count_by_cause` counts an interruption once under each cause its records give.
- For "my street", try `--location` with the road, suburb or substation, then
  `--feeder`. Each company names feeders its own way.
- `return_on_investment_percent` is the disclosed post-tax return, including
  incentive and wash-up effects.
- `line_charge_revenue_per_customer_nzd` mixes homes and businesses. For the lines
  part of a household bill use `nz-electricity power-prices`.
- Check `meta.complete` and `meta.total`: long lists are cut at `--limit`.

## Limits

- These are company disclosures, revised during the year. `meta.file_release` is
  the release month in the file name.
- For a power cut happening now use `nz-utility-outages` or `nz-electricity outages`.
- Published explanations and house numbers are left out, since free text can
  identify a property.
- Nelson Electricity joined Network Tasman from 31 March 2026, and Powerco bought
  Firstlight Network on 31 July 2026; both still appear separately.
- Licence: CC BY 4.0. Attribute to the Commerce Commission.

Exit codes: 2 unknown name or year, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
