---
name: stats-nz
description: "Official Stats NZ figures. Use for CPI and inflation, GDP, wages, unemployment, jobs, card spending, retail, rents and food prices, producer prices, building consents, population, migration, travel to work, livestock slaughter, sheep and cattle numbers by region, farm costs, and greenhouse gas emissions by region or industry. Finds and reads any series in the published release files, plus Infoshare tables. For goods exports and imports by product or country, use nz-overseas-trade."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Stats NZ"
  thecolab.source_type: "official"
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
  thecolab.source_url: "https://www.stats.govt.nz"
  thecolab.allowed_domains: "infoshare.stats.govt.nz,tools.summaries.stats.govt.nz,www.stats.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Stats NZ

## Goal

Return official New Zealand statistics as published, with units, period, status (final, provisional or revised) and seasonal adjustment beside each figure. No login, API key or browser.

## Use this when

- Someone asks for a New Zealand economic, population, farm or emissions figure
- You have a Stats NZ series id, such as `ECTQ.S4AXP`, or need to find one
- You need an Infoshare table or a Stats NZ CSV link

## Do not use this for

- Private, unpublished, embargoed, or authenticated Stats NZ data
- Administrative Data Explorer or OData API calls that require subscription keys
- Geospatial boundaries, maps, or GIS workflows from datafinder.stats.govt.nz
- Census microdata, confidentialised unit records, or custom table-builder extraction
- Figure.NZ or any other republished table. Travel to work is read only from the official Stats NZ place summary
- Travel to education, origin-destination matrices, or a crawl of every geography
- Goods exports and imports by product or country: use `nz-overseas-trade`
- Farm-gate, saleyard or schedule prices: Stats NZ publishes indexes, not those prices
- Redistributing public-data extracts as a standalone dataset

## Preferred workflow

1. Use a headline command if one fits: `cpi`, `fpi`, `gdp`, `population`, `migration`, `place-travel`, `emissions`, `farm`
2. For anything else, run `releases` and choose the release that covers the topic, for example `labour` for wages
3. Run `series-search "words" --release KEY`, then `series ID`
4. If no release has it, run `infoshare search "words"`, then `infoshare options`, then `infoshare get`
5. Use `search` only to find a CSV download link
6. Report the units, period, status and seasonal adjustment shown with the figure, and cite the source URL

Name the release in `series-search`. Without `--release` it reads every release, which takes several minutes the first time.

## CLI

Run with:

```bash
python3 skills/stats-nz/scripts/cli.py <command> [flags]
```

## Commands

- `cpi [--from DATE] [--to DATE] [--json]` - Consumers price index quarterly all-groups index for New Zealand
- `fpi [--from DATE] [--to DATE] [--json]` - Food price index monthly all-groups index for New Zealand
- `population [--region REGION] [--projection YEAR] [--scenario SCENARIO] [--json]` - national population, regional council population, or national projection
- `place-travel PLACE [--address usual|workplace] [--json]` - main means of travel to work for one place summary
- `migration [--json]` - latest estimated long-term migrant arrivals, departures, and net migration
- `gdp [--from DATE] [--to DATE] [--json]` - quarterly headline GDP production and expenditure measures
- `releases [--json]` - release files that hold series, with their topics and id prefixes
- `series-search WORDS [--release KEY] [--limit N] [--json]` - series ids whose title has every word
- `series ID [--release KEY] [--from DATE] [--to DATE] [--limit N] [--json]` - observations for any series in those files
- `emissions --by region|industry [--region R] [--industry I|all] [--gas G] [--seasonal actual|adjusted|both] [--parts] [--from D] [--to D] [--last N] [--json]` - greenhouse gases by region (year ended) or by industry (quarterly)
- `farm slaughter [--item LABEL] [--from D] [--to D] [--last N] [--json]` - national livestock slaughter by month, in head
- `farm stock [--region R] [--item LABEL] ...` - dairy cattle, beef cattle, sheep and other farm counts by region, at 30 June
- `farm costs [--farm-type T] [--item LABEL] ...` - farm expense price index by quarter
- `infoshare search WORDS [--discontinued] [--limit N] [--json]` - find tables
- `infoshare options TABLE [--path P] [--json]` - a table's variables and choices. `options` and `get` also open discontinued tables
- `infoshare get TABLE --select "VARIABLE=CHOICE;CHOICE" [--path P] [--from D] [--to D] [--last N] [--json]` - read cells
- `search QUERY [--limit N] [--json]` - search the Stats NZ large-datasets CSV catalogue

Examples:

```bash
python3 skills/stats-nz/scripts/cli.py cpi
python3 skills/stats-nz/scripts/cli.py cpi --from 2025-03 --json
python3 skills/stats-nz/scripts/cli.py fpi --json
python3 skills/stats-nz/scripts/cli.py population --json
python3 skills/stats-nz/scripts/cli.py population --region auckland --json
python3 skills/stats-nz/scripts/cli.py place-travel UR/auckland --json
python3 skills/stats-nz/scripts/cli.py population --projection 2050 --json
python3 skills/stats-nz/scripts/cli.py migration --json
python3 skills/stats-nz/scripts/cli.py gdp --json
python3 skills/stats-nz/scripts/cli.py series CPIQ.SE9A --limit 4 --json
python3 skills/stats-nz/scripts/cli.py search "gross domestic product" --limit 5 --json
python3 skills/stats-nz/scripts/cli.py releases
python3 skills/stats-nz/scripts/cli.py series-search "average hourly earnings" --release labour
python3 skills/stats-nz/scripts/cli.py series ECTQ.S4AXP --limit 4 --json
python3 skills/stats-nz/scripts/cli.py emissions --by region --json
python3 skills/stats-nz/scripts/cli.py emissions --by industry --industry "Households (transport)" --seasonal adjusted --last 4
python3 skills/stats-nz/scripts/cli.py farm slaughter --item "Cows - Dairy" --last 13
python3 skills/stats-nz/scripts/cli.py farm stock --region Southland --item "Total Sheep"
python3 skills/stats-nz/scripts/cli.py farm costs --farm-type "Dairy farms" --item Fertiliser
python3 skills/stats-nz/scripts/cli.py infoshare search "livestock slaughter"
python3 skills/stats-nz/scripts/cli.py infoshare options "Variable by Regional Council (Annual-Jun)"
python3 skills/stats-nz/scripts/cli.py infoshare get "Variable by Regional Council (Annual-Jun)" --select "Regions=all" --select "Observations=Total Deer" --last 2
```

## Resources

- CLI entrypoint: `scripts/cli.py`
- Release files, Infoshare forms, emissions layout and series notes: `references/api-notes.md`
- Licence and verification: `references/source-notes.md`
- Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live)

## Read the results correctly

- **Totals:** total and subtotal rows sit beside their parts. Never add them together. `emissions` marks each row `total`, `subtotal` or `part`, and Tasman/Nelson already contains Tasman and Nelson
- **Emissions:** production-based accounts. They will not match the Ministry for the Environment's inventory. The files do not say which figures are provisional
- **Missing data:** `value: null` means not available or confidential, never zero. Gaps appear in `missing_periods` or `missing`, with `complete: false`. `series` also says `complete: false` when `--limit` cuts a date range; `observations_in_range` gives the full count. `range_note` says when the dates asked for reach past what the source has
- **Dates:** YYYY, YYYY-MM, YYYY-MM-DD or YYYY.MM, always with two-digit months. `emissions`, `farm` and `infoshare` take only YYYY or YYYY-MM. Anything else is an `invalid_input` error
- **Farm costs:** an index (December 2013 = 1000), not dollars or a price
- **Farm slaughter:** cattle totals split by dairy and beef are not available; the breakdown by class is
- **Same id, new release:** revised figures replace old ones, so give the release name with the figure

## Limits

- **Speed:** Stats NZ's robots.txt asks for 10 seconds between requests. The skill waits that long between requests to the same Stats NZ host, and shares the wait between runs. `series` takes about 15 seconds, and an Infoshare table 45 to 60
- **Cache:** pages are kept for one hour and release files for one day, in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`). `retrieved_at` is the original download time
- **Infoshare ends:** [Stats NZ plans to replace Infoshare in 2027](https://www.stats.govt.nz/tools/we-are-changing-our-data-tools). `infoshare` and `farm` depend on it. The code is all in `scripts/infoshare.py`. Other commands do not use it
- **Not covered:** Aotearoa Data Explorer (needs a key), and release files without a `Series_reference` column. Use `search` to get those files' links
- `place-travel` reads one place per call. A suppressed cell keeps its published confidentiality mark
- Licence: CC BY 4.0. Attribute Stats NZ
