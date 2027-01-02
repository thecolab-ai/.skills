# Source notes

- Primary owner: Ministry of Justice, republished by Figure.NZ
- Primary source: https://figure.nz/table/N6mKukKlOO83cR2o
- Original page: https://www.justice.govt.nz/justice-sector-policy/research-data/justice-statistics/data-tables/
- Data licence: CC BY 4.0
- Declared outbound hosts: figure.nz
- Access mode: public-download (Excel workbook)
- Authentication: none
- Last verified: 2026-12-30 (June years 2016 to 2025, released 16 September 2025)

## How it is found

Figure.NZ's table search for "adoption" lists the current tables. The newest "Adoption applications filed, by court"
table gives the link to the Ministry's workbook, which also holds outcomes, granted by court, and children by gender
and age. Figure.NZ's own CSV downloads for the granted tables answered 503 in three of four tries, so they are not
used. `robots.txt` asks for 5 seconds between requests.

## Workbook

| Sheet | Table |
|---|---|
| 1.Adoption applications | filed, by court |
| 2.Granted applications by court | national outcomes, then granted by court |
| 3.Gender & age of children | numbers, then percentages (only the numbers are used) |

A dash means no information and 0 means zero, by the workbook's own notes. Years are printed as 2024/2025.

Checked on 30 December 2026: courts and area totals add up to the national figure for every year in both tables, and
all 740 filed figures equal Figure.NZ's CSV. Wellington 2025 is 16 filed and 10 granted on Figure.NZ's charts too.

## Tests

`children-adopted.xlsx` is cut from the live workbook, with some courts and all formatting removed.
