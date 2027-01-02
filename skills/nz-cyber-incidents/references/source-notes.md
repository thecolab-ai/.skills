# Source notes

- Owner: National Cyber Security Centre (NCSC), Government Communications Security Bureau. Reports before
  Quarter 3 2024 were made by CERT NZ, which is now part of the NCSC.
- Authentication: none
- Last verified: 2026-12-30
- Index: https://www.ncsc.govt.nz/insights-and-research/insights-reports/
- Only host contacted: `www.ncsc.govt.nz`. robots.txt does not exist (404).
- Licence: CC BY 4.0, https://www.ncsc.govt.nz/legal-privacy-and-copyright/. Images and logos are excluded.
- Requests: the index, one quarter's report, then its "closer look at our numbers" page. Links are followed,
  because the ends of the addresses change from quarter to quarter.
- Published about two months after the quarter ends. Quarter 3 2026 came out in November 2026.

## Coverage on 30 December 2026

The index lists 15 quarters. Ten have a page of tables, Quarter 2 2024 to Quarter 3 2026, and all ten were read.
Older reports are refused (exit 7) with their link.

| Table | Quarters |
|---|---|
| category, individuals, organisations, sector, age | all ten |
| scam-type | 2024-Q2 to 2025-Q2 |
| loss-by-age, loss-size | 2025-Q1 on |

## Checks

- The page must state the total for the quarter asked for, with its dates. Otherwise exit 6.
- That total must match the table of quarters. If not, there is a warning.
- Types of incident must add up to the stated total or to the stated number without specialist cases. True for
  nine quarters. In 2024-Q2 they add to 1,304 against 1,203 stated, which gives a warning.

## Traps

- **Earlier quarters are restated.** Quarter 1 2025 was 1,292 incidents in its own report and is 1,369 in the
  newest, which seems to add specialist cases. `history` gives the newest figures, `summary` gives the report's own.
- **Breakdowns leave out specialist cases** from Quarter 2 2025 on: 1,515 of 1,694 in Quarter 3 2026.
- Ages and sectors cover only people and organisations that gave them. `about` has the report's words.
- Totals by age for losses do not add to the quarter's loss, for the same reason and because of rounding.
- `<10` and `<$10,000` are the NCSC's way of hiding small numbers. They are kept as text, never made 0.
- Losses are kept as printed ("$5.9M"). Quarter 1 2025's age table has no dollar sign, so one is added.
- Category names vary a little between quarters ("credential", "credentials").
- Some reports hold their list of sections inside a `<template>` element.
