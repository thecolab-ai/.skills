# National employment projections

- Source: https://www.jobsandskills.gov.au/data/employment-projections
- Authentication: none
- Last verified: 2026-12-23
- Attribution: © Commonwealth of Australia, Jobs and Skills Australia

The December 2026 detailed workbook uses a February 2026 trended baseline
derived from the ABS Labour Force Survey. In this release the OSCA sheet
is named Table_9 but the internal caption calls it Table 6. Check the
classification in both the title and code heading against the chosen tab.
The one- to four-digit groups on each sheet run from row 10 through the
last group before the skill-level note. There is no pagination.

The national total comes directly from row 18 of Table_2 (ANZSCO) or
Table_7 (OSCA). The lookup checks the title, units, dates and three
100% shares. Only the total row is in scope for this query. The test
workbook uses synthetic figures for this row.

The lookup checks reported changes against both projected levels and
the baseline. It rounds thousands to six decimal places and converts the
workbook ratios to percentages rounded to four places. These decimals
preserve small changes and do not imply forecast precision. A baseline
over 18 months behind the current UTC month triggers a warning. This is
a local freshness check.

[Robots rules](https://www.jobsandskills.gov.au/robots.txt) did not
disallow the page or workbook at verification. The fixture selects nine
rows of cells A through L across the two sheets. Tests wrap them in a
minimal workbook with a shortened footnote and simulated download link.
