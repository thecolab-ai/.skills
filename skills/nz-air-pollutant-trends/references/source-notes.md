# Source notes

- Owner: Stats NZ. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/tools/environmental-indicators/
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Edition list: https://www.stats.govt.nz/indicators/?categoryFiltersID=1625&topicFiltersID=1899 (indicators about air). The newest title matching `<pollutant> concentrations: Data to YYYY` is used
- Last verified: 2026-12-30, editions published 26 September 2024

CSV links are read from the page text. Folder names and letter case differ between pollutants, so they are never built.

| File | Rows | Columns used |
|---|---|---|
| NO2 hourly exceedances, NESAQ standard | 39 | `council`, `site`, `site_classification`, `airshed`, `year`, `hours_exceeding_standard`, `nesaq_standard` |
| NO2 days above WHO guideline | 22 | the same, with `days_above_guideline`, `who_guideline` |
| Annual trends for each pollutant | 9 NO2, 4 SO2, 3 CO, 2 ozone | `site`, `likelihood`, `slope`, `lower_ci`, `upper_ci` |

- NESAQ is the National Environmental Standards for Air Quality
- Queen St has no 2023 row in either NO2 file. Glen Eden, Masterton West, Patumāhoe and Upper Hutt have none in the WHO file
- The page also links a trend file for 114 NZTA sites. It is by site type, not by site, and its findings are in `findings`
- `explanation` is the paragraph on the page that names the site and a cause
- `scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical

Fixtures are the small CSV files and trimmed page text.
