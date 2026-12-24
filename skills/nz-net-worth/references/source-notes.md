# Source notes

- Primary owner: Stats NZ
- Primary source: https://www.stats.govt.nz/assets/Uploads/Household-net-worth-statistics/Household-net-worth-statistics-Year-ended-June-2024/Download-data/household-net-worth-statistics-year-ended-june-2024.csv
- Data licence: Crown copyright, CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.stats.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The direct CSV is publicly accessible even when the release page challenges
cloud connections. Each call checks the same 2024 edition of the three-yearly
survey. Compare [tables 7.01 and 7.02](https://www.stats.govt.nz/assets/Uploads/Household-net-worth-statistics/Household-net-worth-statistics-Year-ended-June-2024/Download-data/household-net-worth-statistics-year-ended-june-2024.xlsx)
with the [CSV dictionary](https://www.stats.govt.nz/assets/Uploads/Household-net-worth-statistics/Household-net-worth-statistics-Year-ended-June-2024/Download-data/household-net-worth-statistics-year-ended-june-2024-csv-dictionary.xlsx).
Use the workbook for age bands, years, units and revision markers. Some
dictionary headings refer to earlier periods. Both tables include all people
aged 15+, assuming zero for unrecorded assets or liabilities. They exclude
business or trust holdings unless mentioned.

Select W999 total individual net worth with T7.01 E1 (median) or T7.02 E3
(mean). Exclude change rows. SE is relative sampling error in percent.
Keep LowerCIB and UpperCIB in the estimate's units without assuming a
confidence level. The workbook marks the June 2021 year revised.

Total counts selected age and measure pairs. Missing, invalid, duplicate or
flagged estimates are skipped. Report malformed line numbers separately.
A missing final 2024 T11.02 W400 D5 E4 row suggests a truncated file.
Exit 2 for invalid filters, 4 blocked, 5 unavailable or 6 if no estimates
survive or the format changes.

The fixture keeps the 64 estimates plus unrelated rows and the final row,
with trailing whitespace trimmed. © Crown, Stats NZ, [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/).

Stats NZ asks for at least 10 seconds between requests in robots.txt.
