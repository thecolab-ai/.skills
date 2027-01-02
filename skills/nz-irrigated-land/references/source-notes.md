# Source notes

- Owner: Stats NZ. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/indicators/irrigated-land-data-to-2022/
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Last verified: 2026-12-30

## region

- Release list: https://www.stats.govt.nz/information-releases/?dateFiltersID=4. Provisional releases and news stories in it are not used
- The newest four releases are tried in turn until a workbook has a table titled "Irrigated land". In December 2026 that is Table 13 of "Year to June 2024 (final)", corrected on 12 May 2025. "Year to June 2025", published 16 April 2026, has no such table
- Row 6 holds the systems, row 7 the years and "% change", and later rows one region each
- `S` is suppressed. `-` is nil or zero

## history

- Indicator list: https://www.stats.govt.nz/indicators/?categoryFiltersID=1625&topicFiltersID=1906. The newest title like `Irrigated land: Data to 2022` is used
- Four chart tables on the page: region, dominant farm type, land use and irrigation system. Hectares to one decimal place
- The indicator page says irrigated land rose from 383,000 hectares in 2002 to 762,000 in 2022. The 2022 regions add to the same total

`scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical. Fixtures: the whole irrigation table, one trimmed table of the 2025 workbook, and the four charts.
