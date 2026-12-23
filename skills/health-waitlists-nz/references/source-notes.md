# Source notes

- Primary source: https://static.info.content.health.nz/docs/publications/waitlist-detail-extract-q1-2026-27.xlsx
- Licence page: https://www.healthnz.govt.nz/copyright (cited in the output, not requested by the skill)
- Authentication: none
- Last verified: 2026-12-23

File: `https://static.info.content.health.nz/docs/publications/waitlist-detail-extract-q{1-4}-{YYYY-YY}.xlsx`.
Quarters follow the financial year: Q1 is July to September. Checked 22 December 2026: Q3 and Q4 2025-26 and
Q1 2026-27 exist. The Q1 file was uploaded on 11 December 2026, about ten weeks after the quarter ended.

## How the newest file is found

The skill starts at the last completed quarter and steps back, up to four names. The host answers 403 for a name that
does not exist, so a missing file and a block look the same. If an older file is used, `meta.warnings` names the ones
that were refused. A timeout or server error stops the search, so an old file is never used just because the new one
failed to load. The newest month in the file must match the quarter in its name.

## Worksheets

- `FSA Waitlist`: Measure, Month End Date, Region, District, Specialty, Waiting under 120 days, Total Waiting
- `Elective Waitlist`: the same, plus Ethnicity after Specialty

Any other column names, a missing cell, a repeated row or an unknown marker is error 6.

## Faults in the source

- **Small counts.** The Q3 and Q4 2025-26 files show counts of 1 to 4 as `<5`. The Q1 2026-27 file shows the real
  numbers. The skill shows every number the file publishes, and anything worked out only from published numbers.
  `<5` appears only where the file itself hid the count.
- **Negative counts.** Fourteen FSA rows between January 2016 and January 2025 have a negative "under 120 days" figure,
  for example -204 for Hawke's Bay gynaecology in January 2025. For any total that includes one, the split at 120 days
  is given as unknown. The total waiting is still given.
- **Combinations with no row.** Most specialties have no row for some districts. The FSA list does give rows of 0, and
  the elective list never does. Neither says why a row is absent, so a total names those districts in
  `districts_without_row`. In the elective list a district can also have a specialty's rows for only some ethnicities.
  A total for a whole district or region does not list the specialties it has no row for; `--by specialty` does.
- **Dates.** The contents sheet says the data starts in July 2015, but rows start in January 2015.
- Each new file restates some earlier months, so quote the file as well as the month.

## Error codes

2 bad input, 4 blocked or every file name refused, 5 source unavailable, 6 file changed.
