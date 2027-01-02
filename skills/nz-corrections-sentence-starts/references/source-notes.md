# Source notes

- Primary owner: Department of Corrections and Stats NZ, republished by Figure.NZ
- Primary source: https://figure.nz/table/a92lzpRKmyZ4b4lR
- Data licence: CC BY 4.0
- Declared outbound hosts: figure.nz
- Access mode: public-download (CSV files and chart tables)
- Authentication: none
- Last verified: 2026-12-30 (June years 1999 to 2024, released 24 October 2024)

## Tables

The newest table of each series is found through Figure.NZ's table search for "Corrections".

| Series | Table | File |
|---|---|---|
| Sentenced prisoner throughput | a92lzpRKmyZ4b4lR | 28 MB, 151,630 rows, read whole |
| Remand prisoner throughput | uT7tAqLVTIYFB1Bi | 26 MB, 170,278 rows, read whole |
| Community sentences, 1999 on | ZbzBiaY38uOKeAMI | 114 MB, over the shared fetcher's 32 MiB limit |
| Post-prison orders, 2003 on | J69cspHClVrokedo | over the limit too; answered 503 when tried |

For the last two, the table page lists the charts made from it, and each chart page holds a small data table whose
caption states every fixed filter. The caption's measure is checked before any figure is used.

`robots.txt` asks for 5 seconds between requests. Downloads answer 503 now and then; the skill waits 10 seconds and
tries again, twice.

## Layout

Each CSV row has year, age, sex, ethnicity, duration, main offence and a count, with "total" values published as rows of
their own. Totals are read from those rows, never added up. There are no zero rows, and the smallest value is 3.
Stats NZ's own explorer has later figures but offers no file link that works without its page.

## Checked on 30 December 2026

- Every value in both files is a multiple of 3 and every row is unique.
- For all 26 years, the parts of each breakdown come within 12 of the published total (rounding).
- Figure.NZ's charts for 2024 show the same prison (6,885 in all, 1,590 of 6 months or less) and remand (15,720) figures.

## Tests

`prison.csv` is cut from the live file (2023 and 2024 totals and single breakdowns). The chart tables are copied from
live pages. `charts.json` and `search-results.json` are the live lists with unused fields removed.
