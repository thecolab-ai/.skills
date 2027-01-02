# Source notes

- Owner: Stats NZ. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/tools/environmental-indicators/
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Edition list: https://www.stats.govt.nz/indicators/?categoryFiltersID=1625&topicFiltersID=1903 (indicators about fresh water). The newest title matching `Groundwater quality: Data to YYYY` is used
- Last verified: 2026-12-30, edition published 24 June 2025

| Command | Where on the page |
|---|---|
| `thresholds` | Chart tables "maximum allowable value (MAV)" and "aesthetic value guidelines" |
| `reference-ranges` | Chart table "outside reference ranges", with separate above and below percentages |
| `rates` | Chart table "Average percentage rate of change per year" (box plot: min, Q1, median, Q3, max) |
| `trends` | CSV linked as "Trend direction, all measures": 24 measures by 5 directions, 120 rows |
| `limit` | The three HTML tables under "About the data", matched by measure name |

- Labels such as `Nitrate (146 of 1173)` carry the counts. A label that cannot be read is skipped and counted
- The reference range chart leaves out nitrate. Its count (431 of 1,009 in the 2024 edition) is read from the sentence beside the chart
- The chart calls dissolved reactive phosphorus "phosphorous" and the CSV calls it `DRP`. All three names work
- Trend directions for one measure must be the five known labels. A measure with fewer is flagged
- `scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical

Fixtures are the page's chart tables and limit tables, and trimmed trend rows.
