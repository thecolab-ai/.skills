# Source notes

- Primary owner: NZ Farmers Livestock
- Primary source: https://mylivestock.co.nz/go/report/marketReports
- Data licence: © NZ Farmers Livestock, no commercial rights granted
- Declared outbound hosts: admin.mylivestock.co.nz, mylivestock.co.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The market report index has separate yard tables. Select the first combined sale (second with `--previous`, after checking date order) from the Waikato table, skipping named standalone weaner reports. Use the date column and cross-check both sale headings. Filenames can be misleading. Require consecutive dates within the printed year, including explicit month changes. Reject future dates. Warn on reports older than 28 days.

Read only the two-page tagged Frankton PDF layout observed for 15–16 and 21–22 December 2026. Bound stream decompression, resolve the embedded font maps and check consecutive cell IDs with the three-ID gap for the disclaimer. Page two can continue a cattle class or start another one. Keep each price cell intact. No independent lot count is published. `total` includes skipped lines. Skip invalid amounts only within aligned rows. If no verified line matches a partial report, exit 6. Fixtures retain abbreviated markup and cell structure with invented amounts. No third-party PDF reader required.

The [online terms](https://mylivestock.co.nz/docs/NZFLL-Terms-Conditions-Online.pdf) reserve intellectual property rights. The site signals reference use and disallows AI training. No cache. Exit 2 for invalid filters or no match, 4 for blocks and rate limits, 5 for unavailable data and 6 for unsupported or incomplete reports.

Both sites’ robots.txt files signal reference use, exclude AI training and disallow GPTBot and other named crawlers.
