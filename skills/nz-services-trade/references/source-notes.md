# Source notes

- Owner: Stats NZ. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/large-datasets/csv-files-for-download/
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Release list: https://www.stats.govt.nz/information-releases/?dateFiltersID=3528. It also holds news stories, so only titles like `International trade: September 2026 quarter` are used
- Last verified: 2026-12-30, release of 2 December 2026

The page's one ZIP download holds five CSV files. Three are used:

| File | Use |
|---|---|
| `output_csv_full.csv` | 2.9 million rows, of which 321,789 have `product_type` `Services`. Read as a stream |
| `services_classification.csv` | 79 service codes and names |
| `country_classification.csv` | Partner codes and names. `TOT` is all countries |

- Columns: `time_ref` (`YYYYMM` of the quarter's last month), `account` (`Exports`, `Imports`), `code`, `country_code`, `product_type`, `value`, `status`
- `status` is `F` final, `R` revised or `C` confidential. A `C` row always has a blank value: 171,828 services rows in this edition
- Codes are hierarchical: `A12092` is the parent of `A120921`. "Passenger", "Freight" and "Other" appear under both sea and air transport, so their names here start with the parent's name
- `revised.csv` repeats changed rows of the full file. It is not read, because adding it would count them twice
- The two-letter partner codes that start with Z are statistical, such as `ZB` ships' bunkering
- A check on the total: services exports of $8,152,958,699 for the September 2026 quarter, against "$8.2 billion" on the release page
- `scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical

Fixtures: trimmed rows of the three files, zipped by the tests.
