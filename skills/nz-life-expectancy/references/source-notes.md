# Source notes

- Primary owner: Stats NZ
- Primary source: https://www.stats.govt.nz/assets/Uploads/National-and-subnational-period-life-tables/National-and-subnational-period-life-tables-2022-2024/Download-data/new-zealand-period-life-tables-2022-2024.csv
- Data licence: Crown copyright, CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.stats.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Use the direct national CSV link on the 30 July 2025 release. The release
page can challenge cloud connections. The CSV was available directly.
Stats NZ publishes separate cohort and abridged tables. This skill reads
only the fixed national 2022–2024 complete period tables. A different
period is an error. An isolated row with another period, invalid UTF-8
or broken CSV quoting is counted in `malformed_line_count` and listed in
`malformed_lines`. Each observation occupies one physical line.
Revisions at the same URL are read on each request.

The [workbook](https://www.stats.govt.nz/assets/Uploads/National-and-subnational-period-life-tables/National-and-subnational-period-life-tables-2022-2024/Download-data/new-zealand-period-life-tables-2022-2024.xlsx)
defines ex in tables 7–18. Use CSV percentiles 2.5, 50 and 97.5 together,
retaining the CSV's extra precision. The middle value is the median
estimate of period life expectancy. The bounds are a 95% credible interval.
Preserve the different terminal age labels in the CSV.

Total counts expected population and sex combinations at the selected age.
A missing, repeated or inconsistent percentile excludes that combination.
Report malformed line numbers separately. A missing final male European
or Other 100+ upper bound suggests truncation of the unpaged file. Fail
if no requested estimates survive in a populated file. Exit 2 for invalid selections, 4 blocked,
5 unavailable and 6 for unverifiable data.

The fixture keeps ex for ages 0, 65, 100, 100+ and 105+ plus one lx row.
© Crown, Stats NZ. Extracted under [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/).

Stats NZ asks for at least 10 seconds between requests in robots.txt.

A header-only file or a selection with no verifiable estimates exits 6.
