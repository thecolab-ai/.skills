# Source notes

- Owner: Ministry of Social Development (MSD).
- Authentication: none
- Last verified: 2026-12-30
- Quarterly index: https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/benefit/index.html
- Monthly index: https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/monthly-reporting/
- Only host contacted: `www.msd.govt.nz`. robots.txt excludes `/search/` and `/s/`, not these files.
- Each command makes two requests: the index page, then the newest workbook linked on it. File names are never built.

## Tables

| Workbook | Table | Periods |
|---|---|---|
| `grants-and-cancels-tables` | grants and cancels by benefit, by region, reasons for all main benefits | 21 quarters |
| `grants-and-cancels-tables` | reasons by benefit, and flows by gender, age and ethnicity | newest quarter only |
| `data-file-monthly-benefits-update`, sheet "Grants & cancels" | grants, cancels and three reasons for five benefit lines | 14 months |

Tables are found by title and row labels, not by position. Sheet names are cut short by MSD and are not used.

## Definitions, from the workbook

- Grants are the formal acceptance of entitlement. Cancellations are the formal process that stops it.
- A quarter is the sum of every event in it. It is a count of events, not people.
- "Other Main Benefits" includes Emergency Benefit and Youth / Young Parent Payment.
- The quarterly "Other" reason includes leaving a course, a child leaving care, and death.
- Counts are randomly rounded to base 3, so parts may not add to the total. `S` is suppressed.
- Ethnicity percentages leave out people with no recorded ethnicity. "Ethnicity not specified" is a share of everyone.
- Kāpiti moved from Central to Wellington from the March 2024 quarter and earlier data was not changed.

The three-reason monthly sheet puts study, travel, prison and obligations failures under "Other".
`scripts/msd_workbook.py` is the reader from `msd-benefits-nz`.
