# Source notes

- Primary owner: Australian Bureau of Statistics
- Primary source: https://www.abs.gov.au/statistics/economy/finance/monthly-household-spending-indicator/latest-release
- Data licence: ABS CC BY 4.0
- Declared outbound hosts: www.abs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the state cross-tab for categories. It has no separate date column.
Require all eight totals to match the latest dated state and territory
chart for the release month. Check the national category chart against
the seasonally adjusted monthly movement in the headline table. Reject
changes to basis, captions, categories, units or expected dates.

The fixture extracts four tables and date fields for October 2026,
omitting styling and surrounding text. Source Australian Bureau of
Statistics, Monthly Household Spending Indicator, released 30 November
2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Exit 2 invalid area, 3 missing time zone, 4 blocked or rate limited,
5 network failure, 6 malformed or inconsistent release.
