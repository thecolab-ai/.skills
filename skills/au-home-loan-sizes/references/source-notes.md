# Source notes

- Primary owner: Australian Bureau of Statistics
- Primary source: https://www.abs.gov.au/statistics/economy/finance/lending-indicators/latest-release
- Data licence: ABS CC BY 4.0 (see SKILL.md)
- Declared outbound hosts: www.abs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET of the Lending indicators release. Read the selected original
average loan size chart table. Check the caption, state order, thousands
unit, amount syntax, consecutive quarters and final reference period.
Ignore the separate national tables of seasonally adjusted values in billions.
As checked, owner occupier data start in September 2016, investor data in
September 2021. These windows may roll forward.

The HTML fixture contains the release fields and final three rows of each
September 2026 chart, trimmed from the Australian Bureau of Statistics
under CC BY 4.0. Exit codes are 2 for invalid or unavailable selections,
3 for unavailable time zone data, 4 for blocks or rate limits, 5 for
other fetch errors and 6 for release or table changes.
