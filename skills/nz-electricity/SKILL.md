---
name: nz-electricity
description: "NZ electricity data. What households pay for power by region or town (average monthly bill, daily charge, cents per kWh, lines share), which power companies are biggest in a region, wholesale spot prices, grid demand, carbon intensity, historical nodal prices, generation by fuel type, solar uptake by region and street, retail margins of the big gentailers, and live power outages for nine lines companies. For other networks use nz-utility-outages. It does not compare plans or quote a price for one home. No login or API key."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Electricity Authority and participating market operators"
  thecolab.source_type: "mixed"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://api.em6.co.nz/ords/em6/data_api"
  thecolab.allowed_domains: "api.em6.co.nz,api.integration.countiesenergy.co.nz,contact.co.nz,emidatasets.blob.core.windows.net,media.genesisenergy.co.nz,outage-centre.api.vector.co.nz,outagereporter.api.vector.co.nz,outages.powerco.co.nz,outages.topenergy.co.nz,public.tableau.com,server.ourpower.co.nz,www.auroraenergy.co.nz,www.ea.govt.nz,www.emi.ea.govt.nz,www.mercury.co.nz,www.mbie.govt.nz,www.meridianenergy.co.nz,www.nzier.org.nz,www.oriongroup.co.nz,www.unison.co.nz,www.welectricity.co.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Electricity

## Goal

Query New Zealand electricity-market and outage information through a small deterministic CLI with human-readable and JSON output, without browser automation, login, private API keys, or local cache state.

This skill ships support for:

- EM6 current regional wholesale spot prices
- EM6 current NZ carbon intensity and renewable percentage
- Electricity Authority EMI trading-period grid demand by New Zealand or zone region
- Electricity Authority EMI final/interim historical energy prices by point of connection
- Electricity Authority EMI monthly generation output by plant, aggregated by fuel type
- Electricity Authority EMI installed distributed-generation trends, including rooftop solar uptake
- Electricity Authority EMI solar installation counts and kilowatt capacity by region and by street
- Electricity Authority average household power bills by network region, and MBIE advertised prices by town
- Electricity Authority retailer market share by network region
- Electricity Authority retail margins for Contact, Genesis, Mercury and Meridian
- Electricity Authority gentailer energy-margin official-source availability checks
- Public outage feeds for supported NZ lines companies

## Use this when

- A user asks for current wholesale electricity spot prices in New Zealand
- A user asks what a normal power bill is in a region, or how much of it goes to the lines company
- A user asks who the biggest power companies are in a region
- A user asks for NZ grid demand or demand by EMI zone
- A user asks for current NZ grid carbon intensity or renewable percentage
- A user wants historical wholesale spot prices for a node or point of connection
- A user wants monthly NZ generation output by fuel type or generation plant
- A user wants installed distributed-generation or rooftop-solar trends by market segment or capacity band
- A user wants the current EMI solar installation snapshot by region, or a bounded street extract for one Statistical Area 2
- A user asks for gentailer energy-margin data and needs to know whether the official Authority source currently exposes machine-readable rows
- A user asks for current or planned public outages from supported NZ lines companies
- A workflow needs public, no-login, machine-readable NZ electricity data

## Do not use this for

- Retail plan comparison, tariff advice, Powerswitch-style savings, or ICP-specific billing questions
- Authenticated EMI API products, EM6 paid feeds, private user data, or account actions
- Current real-time node load, current node generation, or current generation mix; the documented EM6 endpoints for those returned unauthorized in live testing
- Reconstructing gentailer energy margins from spot prices, generation volumes, hedge positions, or retail demand; the `energy-margin` command reports official source availability and points to official alternatives, but does not derive the per-company split
- Turning a published ICP value of `3 or less` into the number 3, or estimating the suppressed count
- An unbounded dump of the street solar file; `solar-streets` requires a Statistical Area 2 name or code and a small result limit
- ICP-specific outage status, outage subscriptions, outage reporting, or fault logging
- Redistributing public-data extracts as a standalone dataset

## Preferred workflow

1. Run `scripts/cli.py` with the narrowest subcommand that answers the task
2. Use `spot --region` for live regional wholesale price snapshots
3. Use `demand --region` for national or EMI zone-level grid demand
4. Use `prices --node ... --from ... --to ...` for historical nodal prices
5. Use `generation --month ... --type ...` for generation by fuel type from EMI monthly data
6. Use `dg-trends`, `dg-latest`, or `dg-summary` for installed distributed-generation and rooftop-solar EMI retail report data
7. Use `solar-regions` for the EMI solar installation snapshot by region, and `solar-streets` only with a Statistical Area 2 name or code
8. Use `power-prices --region` for household bills and `retailers --region` for market share. State the month: the bill figures can be over six months old
9. Use `energy-margin --json` when a task needs the current official status of the Authority gentailer energy-margin source
10. Use `outages --company ...` or `outages --region ...` for lines-company public outage records
11. Use `--json` when another tool or agent needs machine-readable output
12. Mention the upstream source and whether the value is current EM6 data, EMI report/dataset data, an EMI solar-installation CSV, Authority dashboard status, or a distributor outage feed

## CLI

Run with:

```bash
python3 skills/nz-electricity/scripts/cli.py <command> [flags]
```

## Commands

- `spot [--region REGION] [--json]` — current EM6 regional wholesale spot prices in $/MWh
- `carbon [--json]` — current EM6 NZ carbon intensity and renewable percentage
- `demand [--region REGION] [--from DATE] [--to DATE] [--json]` — EMI trading-period grid demand for New Zealand or an EMI zone
- `prices --node NODE [--from DATE] [--to DATE] [--json]` — EMI historical final/interim energy prices for a point of connection
- `generation [--month YYYY-MM] [--type fuel] [--limit N] [--json]` — EMI monthly generation output by fuel type and plant
- `dg-trends [--fuel solar_all] [--market-segment All|Res|SME|Com|Ind] [--capacity All_Total|Small|Large] [--region-type NZ|ZONE|...] [--from DATE] [--to DATE] [--json]` — EMI GUEHMT installed distributed-generation trends
- `dg-latest [--fuel solar_all] [--market-segment All|Res|SME|Com|Ind] [--capacity All_Total|Small|Large] [--region-type NZ|ZONE|...] [--json]` — latest GUEHMT distributed-generation rows
- `dg-summary [--fuel solar_all] [--market-segment All|Res|SME|Com|Ind] [--capacity All_Total|Small|Large] [--region-type NZ|ZONE|...] [--from DATE] [--to DATE] [--yearly] [--json]` — summarise GUEHMT distributed-generation trends
- `solar-regions [--region REGION] [--market-segment Res|Bus|All] [--json]` — EMI solar installation ICP counts and kilowatt capacity by region
- `solar-streets (--region SA2_NAME | --sa2 SA2_CODE) [--market-segment Res|Bus|All] [--limit N] [--json]` — bounded EMI solar installation rows for one Statistical Area 2; default limit 20, hard maximum 100
- `power-prices [--region NAME] [--user all|low|standard] [--from YYYY-MM] [--limit N] [--json]` — average household bill, daily charge, unit rate, use and lines part for 39 network regions, including GST
- `power-prices --source advertised [--region TOWN] [--from YYYY-MM] [--limit N] [--json]` — MBIE quarterly advertised price for 42 towns and New Zealand, split into lines and energy, from 2004
- `retailers [--region NAME] [--from YYYY-MM] [--limit N] [--json]` — each retailer's connections and share, from December 2003
- `energy-margin [--company COMPANY] [--from DATE] [--to DATE] [--json]` — probe the official EA gentailer energy-margin source; when the exact per-company split is not machine-retrievable, return the Authority's retail margins in `retail_margins` ($/MWh, a different measure), guidance, and the official alternatives (EA per-company net profit, gentailer segment financials, retail gross margin, the aggregate figure, and the post-5-Jul-2026 feed)
- `outages [--company COMPANY] [--region REGION] [--all] [--json]` — current public outage records from supported NZ lines companies; `--all` also includes planned, scheduled, or recent records where feeds expose them

Examples:

```bash
python3 skills/nz-electricity/scripts/cli.py spot --region auckland
python3 skills/nz-electricity/scripts/cli.py spot --json
python3 skills/nz-electricity/scripts/cli.py carbon --json
python3 skills/nz-electricity/scripts/cli.py demand --region UNI --from 2026-05-22 --to 2026-05-22 --json
python3 skills/nz-electricity/scripts/cli.py prices --node BEN2201 --from 2026-05-20 --to 2026-05-20 --json
python3 skills/nz-electricity/scripts/cli.py generation --month 2026-04 --type hydro --limit 5 --json
python3 skills/nz-electricity/scripts/cli.py dg-trends --fuel solar_all --market-segment Res --capacity All_Total --from 2025-01-01 --to 2025-12-31 --json
python3 skills/nz-electricity/scripts/cli.py dg-latest --fuel solar_all --market-segment All --json
python3 skills/nz-electricity/scripts/cli.py dg-summary --fuel solar_all --yearly --json
python3 skills/nz-electricity/scripts/cli.py solar-regions --region "New Zealand" --market-segment Res --json
python3 skills/nz-electricity/scripts/cli.py solar-streets --sa2 100100 --limit 20 --json
python3 skills/nz-electricity/scripts/cli.py solar-streets --region "North Cape" --json
python3 skills/nz-electricity/scripts/cli.py power-prices --region Dunedin
python3 skills/nz-electricity/scripts/cli.py power-prices --source advertised --region Hamilton --from 2025-01 --json
python3 skills/nz-electricity/scripts/cli.py retailers --region Dunedin --limit 10
python3 skills/nz-electricity/scripts/cli.py energy-margin --company meridian --json
python3 skills/nz-electricity/scripts/cli.py outages --company vector
python3 skills/nz-electricity/scripts/cli.py outages --region tahawai --json
```

## Resources

- CLI entrypoint: `scripts/cli.py`
- API and dataset notes: `references/api-notes.md`
- Source and licence notes: `references/source-notes.md`

## Notes

- No private API key, username, password, cookie, or browser session is required for implemented commands
- `spot` and `carbon` use EM6 public free JSON feeds from `https://api.em6.co.nz/ords/em6/data_api`
- `demand` uses the public Electricity Authority EMI Demand trends CSV report from `https://www.emi.ea.govt.nz/Wholesale/Reports/W_GD_C`
- `prices` and `generation` use public Electricity Authority EMI CSV dataset files from `https://www.emi.ea.govt.nz`
- `dg-trends`, `dg-latest`, and `dg-summary` use the public Electricity Authority EMI GUEHMT retail CSV report from `https://www.emi.ea.govt.nz/Retail/Reports/guehmt`
- `solar-regions` and `solar-streets` use the public Electricity Authority EMI solar-installation CSVs on `emidatasets.blob.core.windows.net`. Attribute the Electricity Authority. The files are licensed CC-BY 4.0 under the Authority website terms unless a specific collection says otherwise; the listed exceptions do not name these solar CSVs
- Solar-installation capacity is in kilowatts. GUEHMT distributed-generation capacity is in megawatts. Do not mix the two units
- The street CSV has `StatisticalArea2Code` and `StatisticalArea2Name`. It has no Region column. `--region` on `solar-streets` matches the Statistical Area 2 name exactly
- `solar-streets` refuses a request with no Statistical Area 2 filter, and it refuses `--limit` above 100. The download stops at 6000000 bytes and the scan stops at 100000 rows
- An ICP value of `3 or less` is copied through as that text. A blank generation-capacity sum stays null. Neither one is turned into 3 or into 0
- The solar CSVs do not include a publication date. `retrieved_at` is the fetch time, not a data vintage
- `energy-margin` probes the Electricity Authority energy-margin dashboard/article and linked Tableau public workbook; it returns explicit source-unavailable status while those public official surfaces do not expose machine-readable per-company rows, and points to official alternatives (per-company net profit and segment financials, retail gross margin, the EA aggregate, and the aggregate-only feed due from 5 July 2026) so a caller is not left empty-handed
- `outages` uses clean public distributor feeds for Vector, Wellington Electricity, Orion, Powerco, Aurora Energy, WEL Networks, Unison, Counties Energy, and Top Energy
- Vector's public map exposes outage shapes only, so Vector records may only have an approximate centroid and outage type
- `outages` reads those nine networks only. For Northpower, Waipa, Alpine, MainPower, EA Networks, Firstlight, Network Waitaki, Electra and Network Tasman use `nz-utility-outages`. An empty answer names the networks asked; it does not show the power is on
- `power-prices` regions are lines-company areas, so "Hamilton" is `Waikato (WEL Networks)`. The Auckland region leaves out the north and west (`Waitemata (Vector)`). An unknown name is an error that lists the valid ones
- `power-prices --source advertised` models one low-user household and is not what people paid. MBIE's file name carries its date, so the CLI tries the last five quarter dates. No licence statement was found for that file
- `retailers` counts homes and businesses together and lists brands separately, as the source does
- `retail_margins` is the Retail Price Consistency Assessment: retail price less cost, per megawatt hour, for four companies. Never call it the energy margin or a profit
- EM6 regional spot prices are current dispatch-price snapshots and may update every five minutes. A warning names any zone that is missing, has no price or is older than the rest. `spot` and `carbon` also warn (`complete: false`) when EM6's newest reading is over two hours old, and `carbon` when any reading lacks a figure or a time
- On the day the clocks go back, EMI labels the repeated half hours 02:40 and 02:50. `demand` marks them `time_is_label: true`; never give them as clock times. Period ends that were not the clock time when the period ended, in autumn and in spring, are marked `end_is_label: true`.
- `prices` gives `complete: false` and a warning when a day's file is missing, a day lacks trading periods or prices, or the files do not list the node. The average then covers only what was found.
- EMI demand is trading-period report data in GWh. `complete` is false, with a warning, when a day lacks trading periods, as today always does, and recent periods can use final-pricing proxy conventions described by EMI
- `demand` refuses a report (exit 6, no figures) when any row lacks a field or has an unreadable start time, whichever day the row is for. The report is one file made for one request, so a broken row means it did not arrive as EMI writes it. Readable rows for other days are left out with a warning.
- EMI final/interim energy prices are half-hourly by point of connection; recent files may be interim until finalized. The month file wins, then the final daily file, then the interim one. `interim_dates` lists days with a price from the interim file; `unchecked_dates` lists days where a file that takes priority, or may fill a gap, could not be read or arrived damaged, so try those again; `missing_dates` lists days EMI has no file for
- EMI's generation files name the same fuel two ways (`Geo` and `GEO`, `Wind` and `WIN`). `generation` joins them under one name. `--type cogen` picks plants by technology, whatever they burn. `Battery` is what batteries sent out, not new energy, and it is in the total
- `generation` warns, with `complete: false`, about plants that EMI lists on only some days of the month, which is common for coal and peaking gas plants. The total is what EMI lists. Do not say such a plant made nothing on the other days
- EMI generation output by plant is monthly and historical, not current real-time generation mix
- EMI distributed-generation trends are monthly retail report data derived from registry fields; market segments are not mutually exclusive, and Solar+Batteries category changes in November 2023 can create Solar/Other series breaks
- Gentailer energy-margin values are not reconstructed or copied into this skill; the exact per-company split existed only in an EA Tableau dashboard that has been removed (and was never archived), and the collection resuming 5 July 2026 publishes aggregated monthly data only. The `energy-margin` payload's `guidance`, `aggregate_energy_margin`, and `alternatives` fields point callers at the official per-company sources that do exist (net profit, segment financials, retail gross margin)
- Distributor outage feeds vary by company and may omit cause, customer count, or restoration time
- Default output is human-readable; every data command supports `--json` for chaining into other tools
- Avoid high-volume polling; use narrow regions, nodes, date ranges, and months
