# Internet Vacancy Index

- Source: https://www.jobsandskills.gov.au/data/internet-vacancy-index
- Authentication: none
- Last verified: 2026-12-23
- Attribution: © Commonwealth of Australia, Jobs and Skills Australia

The download caption, workbook filename and final month in the “4 digit
3 month average” worksheet must agree. Each row has an occupation code,
title, state and monthly cells. Date headers are Excel dates in the 1900
system. Only the selected column is returned. Decimal averages are rounded
to five places to remove binary floating-point artefacts. A dot is withheld
data. The Notes sheet describes coding uncertainty and suppression.

One download covers all states and periods without pagination. Months
more than two calendar months behind UTC trigger a warning for the latest
release. This is a freshness check, not an agency release schedule.
See the [methodology](https://www.jobsandskills.gov.au/data/internet-vacancy-index/methodology).
The [robots file](https://www.jobsandskills.gov.au/robots.txt) did not
disallow the index or workbook at verification.

The offline fixture selects the first two monthly columns for totals and
three occupations in the November 2026 workbook. The test wraps those cells
in a minimal spreadsheet with a simulated release page and shortened notes.
