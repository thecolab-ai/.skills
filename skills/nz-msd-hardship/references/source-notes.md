# Source notes

- Owner: Ministry of Social Development (MSD).
- Authentication: none
- Last verified: 2026-12-30
- Index page: https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/benefit/index.html
- Only host contacted: `www.msd.govt.nz`. robots.txt excludes `/search/` and `/s/`, not these files.
- Published quarterly, about three weeks after the quarter ends. Two requests for each command.

## Files

Both are found from links on the index page, newest period first. Names are never built.

| Part of the file name | Holds |
|---|---|
| `national-benefit-tables` | sheet "Supplementary - last 5 years" |
| `w-i-supplementary-tables` | one sheet for each region. The region name is in the sheet's heading ("BOP" is Bay of Plenty) |

Each sheet stacks six tables with one column for each quarter: supplementary assistance, grants by type,
dollars by type, grants by reason, dollars by reason, and Civil Defence payments. Tables are found by
their title and by the heading of the label column, not by row number.

## Traps

- Counts are randomly rounded to base 3, so parts may not add to the published total. Totals are MSD's own.
- `S` means suppressed. It is returned as `null` with `grants_withheld: suppressed`.
- National units ("Other regions") hold most food and electricity grants, whatever region the person lives in.
- From June 2023 MSD moved some housing costs from "Other" to "Accommodation Related". These two differ
  from fact sheets published before then.
- The national table has an "Emergency Housing Grant" row. The regional tables do not.

`scripts/msd_workbook.py` is the reader from `msd-benefits-nz`. A sheet whose tables no longer match is an
error (exit 6). In `regions`, one unreadable sheet is left out and named, and the answer is `partial`.
