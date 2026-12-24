# Source notes

- Primary owner: Stats NZ
- Download page: https://www.stats.govt.nz/large-datasets/csv-files-for-download/overseas-merchandise-trade-datasets/
- Data licence: CC BY 4.0, stated at https://www.stats.govt.nz/about-us/copyright/
- Declared outbound hosts: www.stats.govt.nz,www3.stats.govt.nz
- Access mode: public-download
- Authentication: none
- Update cadence: monthly. The newest three months are provisional. All files are reissued each September after the confidentiality review
- Last verified: 2026-12-23

`www.stats.govt.nz/robots.txt` sets `Crawl-delay: 10`. `www3.stats.govt.nz` has no robots.txt (404); the skill uses the same delay there.

## File choice

Links are read from the download page and never built, because folder names change case and revised files move.

| Months needed | File | Reason |
|---|---|---|
| A year with a yearly file (2015 onward) | `YYYY_Exports_HS10_by_Country.zip` or the imports file | One download, 5 to 12 MB |
| One or two months of the current year | Monthly CSV by country | 5 to 11 MB each |
| Three or more months of the current year | `YYYY_HS10_by_Country_by_Port.zip` | One download, about 28 MB |
| Any selection that includes confidential items | Monthly CSVs, and the port file for months without one | The port file leaves those values blank |

On 22 December 2026, November 2026 exports came to $7,361,423,648 in the monthly file and $7,300,104,339 in the port file. The gap is exactly the $61,319,309 of confidential items. Values for every other code matched. Quantities can differ by a unit or two, because the port file rounds each port.

If a download passes the 32 MB read limit in `lib/nzfetch.py`, the skill stops with an error.

## Columns

Yearly files use short names (`hs`, `uom`, `total_export_FOB`, `cif`). Monthly and port files use long ones (`Harmonised System Code`, `Total Exports ($NZD fob)`, `Imports ($NZD cif)`). Columns are matched by name; a missing or repeated column is an error. Numbers can contain commas. A blank value is accepted only on code 9809000000.

A month that the page says a file covers, but that has no rows in the file, is an error. So is a calendar month inside the requested range that no listed file covers.

## Presets

Presets are HS prefixes plus, for lamb, mutton and venison, words in the official description. "Sheep (excluding lamb)" counts as mutton. Wheat and maize include codes declared as seed: in November 2026 11,000 of 29,000 tonnes of wheat came in under the seed code. Run `codes --product NAME` to see what a preset covers.

`latest_data` is the newest month listed on the download page. A warning appears when it is more than three months old.

Fixtures are trimmed rows from the November 2026 monthly and port files and the 2025 yearly files.
