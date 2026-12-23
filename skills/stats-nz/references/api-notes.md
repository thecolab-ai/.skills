# Stats NZ API Notes

## Implemented public sources

- Stats NZ large-datasets CSV catalogue: `https://www.stats.govt.nz/large-datasets/csv-files-for-download/`
- Estimated population indicator: `https://www.stats.govt.nz/indicators/population-of-nz/`
- Stats NZ regional place summaries: `https://tools.summaries.stats.govt.nz/places/RC/<region-slug>`
- Infoshare (search, table choices, CSV): `https://infoshare.stats.govt.nz/SearchPage.aspx`
- National population projections release: `https://www.stats.govt.nz/information-releases/national-population-projections-2024base2078/`

The CLI is read-only. `scripts/polite.py` waits 10 seconds between requests to the same host, keeps pages for one hour and release files for one day, and shares both between runs.

## Dataset discovery

The large-datasets catalogue embeds JSON in `pageViewData`. The CLI reads `PageBlocks[].BlockDocuments[]` and discovers current release CSV URLs by title:

- CPI: title contains `Consumers price index` and `index numbers`
- GDP: title contains `Gross domestic product`
- Migration: title contains `International migration` and `estimated migration by age and sex`

The release-specific CSV paths change when Stats NZ publishes a new release, so commands do not hard-code current file URLs.

## Wired series

- `CPIQ.SE9A` - Consumers price index, all groups, New Zealand, quarterly index
- `SNEQ.SG01RSC00B01` - GDP production measure, chain-volume, seasonally adjusted, total
- `SNEQ.SG01RSC01B01PC` - GDP production measure, quarterly percentage change
- `SNEQ.SG01RSC01B01AC` - GDP production measure, same-quarter previous-year percentage change
- `SNEQ.SG02RSC00B15` - GDP expenditure measure, chain-volume, seasonally adjusted, total
- `SNEQ.SG02RSC31B15PC` - GDP expenditure measure, quarterly percentage change

## Any series in a release file

`scripts/releases.py` lists 29 releases by title words and id prefixes. On 22 December 2026 their files held more than 180,000 distinct series; property transfers account for about 111,000 of them. `series` tries the releases that use the id's prefix, in order, and stops at the first file that holds it. `--release` also accepts words from any catalogue title.

- Columns are found by name. The household labour force file puts `Series_reference` third, some files spell `MAGNITUDE` as `MAGNTUDE`, and the living-costs file uses `series_ref`, `quarter` and `index`.
- `MAGNITUDE` is a power of ten. `units_label` puts it in words, for example `Dollars (millions)`.
- Two releases can share a prefix. `SNEA` is in GDP and national accounts; `BDCQ` is in two business releases.
- The labour zip repeats its series in separate tables, so only the combined `lms-…tables` file is read.
- `HLFA` holds several annual series with the same title, one for each quarter the year can end in. Compare `last_period` to choose.
- Files without series ids, such as international trade, business operations and the enterprise survey, are not read. The serious injury file uses a different id and period format and is not read either.

## Emissions

- **Region:** `year` is the published "year ended" label. In the 2025 file, five industry splits stop at 2024; `missing` lists them.
- **Industry:** quarterly, with `Actual` and `Seasonally adjusted` rows. Other gases are published only for totals.

## Infoshare

Infoshare has no API. `scripts/infoshare.py` posts its search form, opens the table, and downloads CSV with status flags turned on. The site carries the anonymous session in the address, so no cookies are used.

- Infoshare flags only figures that are not final. If nothing in the download is flagged, it leaves out the flag columns, and the skill reports `Final`.
- `..` means not available.
- A request is limited to 20,000 cells here. Infoshare allows 100,000.
- Infoshare has maintenance windows; the skill then reports an outage.
- To replace it: remove `infoshare.py` and the `infoshare` and `farm` commands in `cli.py`.

## Command notes

- `cpi` reports the latest all-groups CPI index and computes quarterly and annual percentage change from the same series.
- `population` without flags reads the Stats NZ population indicator. `--projection YEAR` reads the national population projections graph CSV. `--region REGION` reads the regional council place summary and extracts the latest estimated resident population. That ERP read is unchanged.
- `place-travel CLASS/slug` reads one `https://tools.summaries.stats.govt.nz/places/CLASS/slug` page. It returns main-means-of-travel-to-work rows for usual residence (`--address usual`, the default) or workplace address (`--address workplace`). Each row keeps mode, mode code, period, percent, people count, units, and any confidentiality indicator. The call is bounded to one URL, 15 seconds, 2 MB, and 40 rows. It does not use Figure.NZ.
- `migration` filters the migration age/sex CSV to long-term migrant totals by month, sex `TOTAL`, age `TOTAL`, and computes net migration as arrivals minus departures.
- `gdp` reports the latest wired production and expenditure headline series from the quarterly GDP CSV.
- `search` searches public CSV catalogue titles and returns source URLs.

## Refresh cadence

- CPI: quarterly
- GDP: quarterly
- International migration: monthly
- National estimated population: quarterly
- Regional estimated resident population: annual
- National population projections: periodic release, not every quarter

## Auth and omitted surfaces

Implemented sources need no API key, username, password, cookies, or browser session.

The modern Stats NZ OData/API and Administrative Data Explorer surfaces were not shipped because public discovery indicated subscription-key or registration requirements. Geographic data from Datafinder is also not shipped because this lightweight CLI focuses on official statistics and CSV/time-series workflows rather than GIS extraction.
