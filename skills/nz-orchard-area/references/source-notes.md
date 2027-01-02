# Source notes

- Owner: Stats NZ, with the Ministry for Primary Industries. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/information-releases/?dateFiltersID=4
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Release list: https://www.stats.govt.nz/information-releases/?dateFiltersID=4. Provisional releases and news stories are not used
- Last verified: 2026-12-30

## census

- A farm census is held every five years (2012, 2017, 2022, 2027). The newest listed final release for such a year is used
- Workbook: "results by regional council, territorial authority, and farm type – revised", dated 3 May 2024. The revisions were to livestock, fertiliser and poultry
- Table 1 has regions and Table 2 territorial authorities. Row 4 has line codes, row 5 descriptions, row 6 units, then one place in each row. Table 3 (farm type) is not read
- Crops are found by line code: `lc6609` and `lc8500` to `lc8885` fruit, nuts and hops, `lc9005` to `lc9303` vegetables, `lc9424` to `lc9595` flowers and nursery, `lc9752` and up indoor
- `S` is suppressed. Stats NZ says confidentiality is protected by "adding noise to data at an individual farm level"
- The final response rate for 2022 was 73 percent

## recent

- The newest four yearly releases are tried in turn until a workbook has "Area planted in outdoor fruit" and "Harvested area of outdoor vegetables". In December 2026 those are Tables 9 and 10 of "Year to June 2024 (final)". "Year to June 2025" has neither

`scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical. Fixtures: 14 crops for all places in 2022, and both 2024 crop tables.
