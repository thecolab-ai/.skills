---
name: nz-overseas-trade
description: "New Zealand goods exports and imports by product (HS code), country and month since 2015, from Stats NZ. Use for 'who buys our lamb', 'how much wine did we sell to the US', 'where do our solar panels come from', dairy, beef, wool, log and kiwifruit export values, imported urea or palm kernel, and average value per kilogram. Not services trade, tariffs, or farm-gate, saleyard or shop prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "Stats NZ"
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
  thecolab.source_url: "https://www.stats.govt.nz/large-datasets/csv-files-for-download/overseas-merchandise-trade-datasets/"
  thecolab.allowed_domains: "www.stats.govt.nz,www3.stats.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ overseas trade

## Goal

Return New Zealand's goods exports and imports, by product, country and month, from Stats NZ's published files. Each figure carries its units, period and whether it is provisional.

## Workflow

1. For farm products, start with `farm`. It puts one month beside the same month a year earlier
2. For one product, use `trade --product NAME`, or `trade --flow exports --hs CODE`
3. If you do not know the HS code, run `codes --flow exports --words "..."`
4. Choose the grouping with `--by month`, `country`, `code` or `total`
5. Report the period, the status and the value basis. Use the notes in the output when you quote an average value

## Commands

- `farm [--product NAME]... [--inputs] [--month YYYY-MM] [--json]` - farm exports, or imported farm inputs, beside the same month a year earlier
- `trade (--product NAME | --flow exports|imports [--hs CODE]... [--words W]) [--country C] [--by month|country|code|total] [--months N | --year Y | --from M --to M] [--limit N] [--json]`
- `codes (--product NAME | --flow F --hs CODE | --flow F --words W) [--year Y] [--limit N] [--json]` - official HS codes, descriptions and what a preset includes
- `products [--json]` - presets and their HS codes

```bash
python3 skills/nz-overseas-trade/scripts/cli.py farm
python3 skills/nz-overseas-trade/scripts/cli.py farm --inputs --json
python3 skills/nz-overseas-trade/scripts/cli.py trade --product lamb --by country --limit 10
python3 skills/nz-overseas-trade/scripts/cli.py trade --product logs --country china --months 13
python3 skills/nz-overseas-trade/scripts/cli.py trade --flow exports --hs 2204 --country usa --year 2026 --by total --json
python3 skills/nz-overseas-trade/scripts/cli.py trade --flow imports --words "photovoltaic" --by country --limit 5
python3 skills/nz-overseas-trade/scripts/cli.py codes --flow exports --words "kiwifruit"
python3 skills/nz-overseas-trade/scripts/cli.py products
```

Omit `--country` for all countries. For all goods, supply `--flow` alone in `trade`. Blank filters are errors. Use a four-digit calendar year.

Export presets: `lamb`, `mutton`, `beef`, `beef-chilled`, `beef-frozen`, `venison`, `dairy`, `whole-milk-powder`, `skim-milk-powder`, `butter`, `milk-fat`, `cheese`, `wool`, `wool-greasy`, `wool-scoured`, `logs`, `kiwifruit`. Import presets: `urea`, `dap`, `potash`, `phosphate-rock`, `palm-kernel`, `wheat`, `maize`.

## Read the results correctly

- **Average value is not a price.** It is value divided by quantity across every cut, grade and contract. Do not present it as a farm-gate, saleyard, schedule or shop price. It moves when the product mix changes, and small volumes make it jump
- **Value basis:** exports are free on board and include re-exports, by destination. Imports include insurance and freight, by origin. All values are NZ dollars, not adjusted for season or inflation
- **Provisional:** the newest three months can change. Each September Stats NZ reissues earlier files
- **No record is not zero:** Stats NZ leaves out codes that were confidential or not traded that month. Confidential items are pooled under code 9809000000
- **Mixed units:** if codes use different units, the quantity and average are left blank. Use `--by code`
- **`value_status`:** `published`, `withheld` (the value is `null`), `partly withheld, too low`, or `no record`. `status` is separate: it says only whether the release is provisional or final.
- **`complete: false`:** rows were cut by `--limit`, confidential values were withheld, part of the `--year` is not out yet (`months_not_published`), or a month or farm product has no record (`months_without_records`, also on each `codes`, `--by code` and `--by country` row; `products_without_records`), which can mean confidential. `meta.total` always covers every row
- **Missing months:** if Stats NZ lists no file for a month you asked for, the command fails and names it. `months_without_records` is different: the file exists but holds no such trade
- **Wool:** compare one micron band at a time with `--by code`

## Limits

- Stats NZ's robots.txt asks for 10 seconds between requests, so a first run takes 15 to 60 seconds. Files of up to 32 MB are kept for one day in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`)
- Files start in January 2015. Data by New Zealand port is not offered
- For tariff rates use `customs-tariff-nz`. For trade price indexes use `stats-nz` with release `trade-indexes`
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/). Attribute Stats NZ

## Resources

- `scripts/cli.py`, with request pacing in `scripts/polite.py` (keep it identical to the copy in `stats-nz`)
- `references/source-notes.md`: file choice, column names and checks
- `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live)
