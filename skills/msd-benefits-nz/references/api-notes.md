# MSD Benefits NZ - API and dataset notes

## Quarterly workbooks (Mar_20 onwards)

Found from links, never from a fixed name:

- newest quarter: `https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/benefit/index.html`
- older quarters: `.../benefit/archive-<year>.html`

File names follow `quarterly-benefit-fact-sheets-<tables>-tables-<month>-<year>.xlsx`, sometimes with a
number in front, and one 2020 file leaves out `tables`. The tables used are `national-benefit`, `nzs-and-vp`,
`sanctions`, `work-and-income-regions`, `regional-council`, `ta`, `auckland-boards` and `service-centre`.
Files are published about three weeks after the quarter ends.

Each quarter is answered from the workbook published for it. `trend` uses the newest workbook's five-year
table, the one published just before that window for the years before it, and the CSV up to Dec_19.

## Monthly workbook

Linked from `.../statistics/monthly-reporting/` as `data-file-monthly-benefits-update-<month>-<year>.xlsx`.
It covers about 14 months. The weekly updates stopped in October 2024.

## Workbook traps

- Sheets stack several tables; sheet names change slightly between years.
- Some headers are Excel date serials, and one release stores "Dec-20" as 20 December 2020. Counts such as
  45,876 are also valid serials, so a serial is only read as a date in a row of evenly spaced dates.
- Some numbers are stored as text (`8,376`). `S` is suppressed and `-` is not published.
- Every table's own period must match the file name, or the command stops with exit `6`.
- The June 2020 regional council file has a stray formula typed into one cell. Reading that cell fails.

## December 2019 CSV release (Dec_14 to Dec_19)

"Benefit fact sheets" statistics, December 2019 release. These are static CSV files served over plain HTTPS GET with no login, API key, cookie, or bot challenge. Content-type is `text/csv`.

## Wired endpoints

All three files live under:

```
https://www.msd.govt.nz/documents/about-msd-and-our-work/publications-resources/statistics/benefit/2019/
```

| CSV key  | File                                                          | Size    | Data rows |
|----------|--------------------------------------------------------------|---------|-----------|
| national | `national-level-benefit-data-dec-19.csv`                     | ~3.6 MB | 25,874    |
| nzs      | `new-zealand-superannuation-and-veteran-s-pension-dec-19.csv`| ~87 KB  | 748       |
| region   | `work-and-income-region-level-benefit-data-dec-19.csv`       | ~12.6 MB| 94,916    |

All parse cleanly with Python stdlib `csv.DictReader` (UTF-8 with BOM, handled via `utf-8-sig`).

## Schemas

**national** header:
`Quarter, Benefit_Group, Benefit_Subgroup, Incapacity_or_Child_age, Continuous_duration, Gender, Age_Group, Ethnicity, Count`

- `Benefit_Group`: `Jobseeker Support`, `Sole Parent Support`, `Supported Living Payment`, `Youth Payment and Young Parent Payment`, `Other Main Benefits`
- `Age_Group`: `18-24`, `25-39`, `40-54`, `55-64`, `Age suppressed`
- `Gender`: `Female`, `Male`, `Gender suppressed`
- `Ethnicity`: `Maori`, `NZ European`, `Pacific peoples`, `All other ethnicities`, `Ethnicity suppressed`, `Unspecified`

**nzs** header (same as national except age column):
`Quarter, Benefit_Group, Benefit_Subgroup, Incapacity_or_Child_age, Continuous_duration, Gender, Age_group2, Ethnicity, Count`

- `Benefit_Group`: `New Zealand Superannuation`, `Veteran's Pension`
- `Age_group2`: `Under 65`, `65 and over`, `Age suppressed`

**region** header (adds `Region`, drops `Continuous_duration`):
`Quarter, Region, Benefit_Group, Benefit_Subgroup, Incapacity_or_Child_age, Gender, Age_Group, Ethnicity, Count`

- `Region` (MSD Work and Income service regions, not regional councils): `Auckland Metro`, `Bay of Plenty`, `Canterbury`, `Central`, `East Coast`, `Nelson`, `Northland`, `Other region`, `Southern`, `Taranaki`, `Waikato`, `Wellington`
- `Benefit_Group`: `Jobseeker Support`, `Sole Parent Support`, `Supported Living Payment`, `Other Main Benefits` (no Youth Payment in this file)

## Quarters

All three files span `Dec_14` through `Dec_19`, quarterly:
`Dec_14, Mar_15, Jun_15, Sep_15, Dec_15, ... Mar_19, Jun_19, Sep_19, Dec_19`.

This release ends at `Dec_19`. The CLI uses it only when a quarter up to Dec_19 is asked for, and in `trend`.

## Caveats

- **Frozen historical series.** This is the December 2019 release in this exact flat-CSV schema; it is not updated. Later quarters come from the workbooks above.
- **Confidentiality suppression.** MSD randomly rounds counts and replaces small cells with `... suppressed` / `Unspecified` category labels. The CLI sums these into totals and surfaces them as their own breakdown rows; do not treat a single cell as an exact case count.
- `Count` is an integer recipient count. Totals are exact sums of the rows matched by the chosen filters and quarter.
- The CLI is read-only and writes no cache files; it fetches the live CSV for each command.

## Command behaviour

- For quarters up to Dec_19, breakdown flags can be combined, because the CSV has one row per combination.
  A missing column for any requested breakdown returns a schema error.
- `nz-super` uses `Age_group2`: Under 65 / 65 and over in the CSV, five-year bands in the workbooks.
- With `--json`, errors also print `{"meta", "results": [], "error"}` on stdout.
