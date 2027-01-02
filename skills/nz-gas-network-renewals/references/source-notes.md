# Source notes

- Primary owner: Commerce Commission
- Primary source: https://www.comcom.govt.nz/regulated-industries/gas-pipelines/gas-pipelines-performance-and-data/information-disclosed-by-gas-pipeline-businesses/
- Data licence: CC BY 4.0, third-party material excepted (https://www.comcom.govt.nz/using-our-website/copyright/)
- Declared outbound hosts: www.comcom.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Files

The index links `GDB_ID_Full_<version>.csv.gz` (distribution, 2.4 MB, 212,544 rows) and
`GTB_ID_Full_<version>.csv.gz` (transmission, 0.6 MB, 60,726 rows). The highest version
wins. Release dates come from `GDB_ID_Version_History.json` and its GTB twin. Rows keep
the version in which they were last changed, so older `VERSION` values are normal.
robots.txt excludes only /admin, /dev and error pages.

## Sections used

- `11a(i)` description "Asset replacement and renewal": forecast by year, nominal and constant.
- `11a(iv)`: the same spending by asset, constant prices, six years. Its total equals the
  constant price line of 11a(i) in every plan from 2013 to 2026.
- `6a(i)` and `6a(iv)`: actual spending, in total and by asset.
- `12a`: condition. `UNITS` (km, No.) is how the asset is counted, not the unit of the
  value. Grades are shares. The 2021 Powerco IP PE main pipe has grade 3 above 1 and
  the 2022 Powerco LP steel service pipe grades sum to 1.9603. These classes are skipped
  with a warning. A total up to 1.025 allows for rounding of five grades to two decimals.
- "% of asset forecast to be replaced" is 0 to 100 for GasNet and Vector and 0 to 1 for
  Powerco and First Gas Transmission. First Gas Distribution has used both.

Grade wording is from the definitions in the gas transmission information disclosure
determination 2012, consolidated 3 April 2018:
https://www.comcom.govt.nz/assets/pdf_file/0026/78803/Gas-Transmission-information-disclosure-determination-2012-consolidated-3-April-2018.pdf

Transmission rows before the 2025 disclosure have `NA` for both period columns. Actual
values still have their disclosure year. Forecast values have no usable year at all.
Owners before First Gas (Vector Transmission, MDL) are in the file but not offered.
