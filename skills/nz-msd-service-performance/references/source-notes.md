# Source notes

- Owner: Ministry of Social Development (MSD).
- Authentication: none
- Last verified: 2026-12-30
- Index: https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/corporate/annual-report/index.html
- Only host contacted: `www.msd.govt.nz`. robots.txt excludes `/search/` and `/s/`, not these files.
- Requests: the index, the newest year's page, then its full PDF (3.3 MB, 220 pages for 2026). About 20 seconds.
- Published each October for the year to 30 June. MSD also makes a web version later, without the measures.

## What is read

The contents pages give the page ranges, so only about 70 of the 220 pages are read.

| Command | Pages in the 2026 report | Holds |
|---|---|---|
| `kpis` | 20 to 28 | 18 KPIs. 16 have figures for three years, two are described in words |
| `measures` | 64 to 120, 207 to 214 | 97 measures under 23 appropriations |

`scripts/pdf_text.py` gives each line's cells with their positions. Columns are found from the table headings
on each page.

## Checks

- Each appropriation states how many measures it has ("Achieved 2 out of 3 performance measures"). If that
  number was not read, the answer is `partial` and names the appropriation. All matched in the 2026 report.
- KPIs must run from 1 without a gap.
- The newest year in the table headings must be the report's own year, or the command stops (exit 6).
- A measure without a standard or a result is kept with `null`, named in `warnings`, and marked `partial`.

## Traps

- The column on the left is last year's result, not this year's.
- The status column is a picture, so it is not returned. Nothing here works out whether a standard was met.
- A measure's sentence usually ends "will be no less than". The standard finishes it.
- KPI 7, first contact to first payment, includes time the client takes to supply information. The five-day
  benefit measure starts only when everything has been received. The student loan and allowance measures end at
  the first assessment, which may not be the final one.
- Some measures are also KPIs. The KPI has three years and results for Māori and Pacific clients.
- "Note 1" means something different under each appropriation. Notes are attached only from the same one.
