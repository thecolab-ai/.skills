# Source notes

- Primary owner: Stats NZ
- Primary source: https://www.stats.govt.nz/publications/?categoryFiltersID=139&dateFiltersID=4&filters=Information+releases%2CAgricultural+production+statistics&start=0
- Data licence: Stats NZ CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.stats.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Use the first result on the newest-first index. Verify first-page length, order, matching publication path, date and title, and one XLSX download. The release date is assumed NZ local. Warn on releases older than 460 days. Reject future dates and changes to the following-year publication pattern. Observe the ten-second robots crawl delay.

The [2025 workbook release](https://www.stats.govt.nz/information-releases/agricultural-production-statistics-year-to-june-2025/) contains Table 8 on worksheet 9. The offline fixture adapts its headings, notes and selected rows. Tests fill unused rows synthetically. Check both panels against the region and aggregate labels and both years before filtering. Footnote 5 overrides the apparent zero values for Nelson in 2025. Recheck all assumptions before adapting to the next release.

An unreadable measure skips its crop and region. One unreadable regional label skips the associated crops in that panel. A duplicate label makes both rows in that panel ambiguous. Multiple displaced labels in a panel, changed headings or missing footnotes fail verification. Counts include skipped crop rows.

[Stats NZ copyright](https://www.stats.govt.nz/about-us/copyright/) requires attribution. This extract changes format and flags suppression. No cache. Exit 2 for invalid input, 4 for blocks or rate limits, 5 for unavailable data and 6 for changed formats or dates.
