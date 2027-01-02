# Source notes

- Owner: Ministry of Social Development (MSD).
- Authentication: none
- Last verified: 2026-12-30
- Directory: https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/information-releases/index.html
- Only host contacted: `www.msd.govt.nz`. robots.txt excludes `/search/` and `/s/`, not these pages.
- Requests: the directory, one index for each portfolio, then one page for each list. All portfolios for one
  month is about 14 pages and 20 seconds. The limit is 18 lists in one command.

## How far back

| Portfolio | First list | Note |
|---|---|---|
| Social Development and Employment | September 2018 | weekly lists from August 2021 to December 2023, monthly otherwise |
| Associate Minister, Disability Issues, Youth | August or September 2022 | monthly, some months missing |
| Associate Minister of Housing | March 2024 | some months missing |
| Child Poverty Reduction | May 2024 | monthly |
| Seniors | none here | on the [Office for Seniors site](https://officeforseniors.govt.nz/our-work/reports-to-the-minister-for-seniors/) |

## Page layouts, all handled

- From 2025: a date heading, then a title and a "Report number:" line for each report. One date covers every
  report under it. Some pages use bold text for the dates, or headings for the titles.
- Before that: a table of title, report number and date received. The column order varies, and one list has two
  columns the wrong way round.
- Weekly lists are named by the Monday. `--month` reads every week that touches the month and keeps reports
  dated in it.

## Odd records

- A withheld title is printed as its provision, such as `S9(2)(f)(iv)`. It is kept as printed with `title_withheld: true`.
- `N/A` report numbers become `null`. Two numbers in one cell are kept as printed.
- An impossible date, such as `10/04/2242`, becomes `null` and marks the answer `partial`.
- A date outside the list's own period is kept as printed and named in `warnings`.
- Every `REP/` number on a page is compared with what was read. Any that was missed is named, and the answer is `partial`.
- A report on several portfolio lists is given once when its number, title and date all match.

Checked on 104 lists and about 1,400 reports, from September 2018 to November 2026.
