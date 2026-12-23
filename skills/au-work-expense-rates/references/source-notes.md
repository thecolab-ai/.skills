# Source notes

- Primary owner: Australian Taxation Office
- Primary source: https://www.ato.gov.au/individuals-and-families/income-deductions-offsets-and-records/deductions-you-can-claim/work-related-deductions/cars-transport-and-travel/motor-vehicle-and-car-expenses/expenses-for-a-car-you-own-or-lease/cents-per-kilometre-method
- Data licence: ATO copyright notice linked in SKILL.md
- Declared outbound hosts: www.ato.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Additional ATO source for home expenses
https://www.ato.gov.au/individuals-and-families/income-deductions-offsets-and-records/deductions-you-can-claim/working-from-home-expenses/fixed-rate-method

One GET of the selected page, no paging observed. The trimmed fixtures retain
the headings, update dates and rate lists, plus the car limit. Check every
year and unit including linked text for older years. Expand pairs joined by
"and". Reject duplicate years and gaps. At verification the car list covered
2020–21 through 2026–27 and the home list ended in 2025–26.

Exit 2 for malformed or unlisted years, 3 for missing time zone data,
4 for blocking or throttling, 5 for other fetch failures and 6 for page
changes or unexpected rates. Compare with the rate list for the requested
income year. Ignore worked examples.
