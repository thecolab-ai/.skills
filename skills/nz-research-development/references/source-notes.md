# Source notes

- Owner: Stats NZ. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/. Country comparisons are from the OECD Main Science and Technology Indicators
- Primary source: https://www.stats.govt.nz/information-releases/?dateFiltersID=108
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Release list: https://www.stats.govt.nz/information-releases/?dateFiltersID=108. Titles like `Research and development survey: 2025` are used
- Last verified: 2026-12-30, 2025 survey. The 2026 survey, covering all three sectors, is due in 2027

## Files

- The CSV has about 55,000 rows (9 MB): `Variable`, `Breakdown`, `Breakdown_category`, `Year`, `RD_Value`, `Status`, `Unit`, `Footnotes`, `Relative_Sampling_Error`
- The CSV notes file has the 36 numbered footnotes. Those that apply to an answer are in `meta.footnotes`
- Two workbooks hold the same figures and are not read

## Codes

- `Variable` is a code and a name, such as `_09a_Source_of_Funds:_Overseas:_Overseas_organisation_in_the_same_group`. The skill shows code `09a` and the name with spaces
- 126 measures have six breakdowns. Codes 92 to 95 are the shares of GDP by country
- `...` not collected, `..` not applicable or no data, `C` confidential, `S` suppressed for quality. `R` in `Status` is revised and `P` provisional
- A dot or a marker in the sampling error column means none is published. Some figures have none because every unit answered

Business counts are randomly rounded to base 3. Most 2025 respondents reported for the year to 31 March 2025.

`scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical. Fixtures: 11 measures of the 2025 CSV and the whole notes file.
