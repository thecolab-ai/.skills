# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/contributions/savings-suspensions
- Data licence: Adapted from Inland Revenue, Crown copyright CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [IRD KiwiSaver datasets](https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets)
include a rolling monthly workbook. One download reads Suspensions1
(type) and Suspensions2 (duration in months). First-of-month dates label
the reporting months. Check for continuous, matching columns across the
two tables and reconcile both totals and available components.

As a local freshness check, reject workbooks ending in a future or
unfinished NZ month or over 70 days ago. Revisions can affect earlier
months. The CC BY 4.0 fixture retains headers and the first and last
columns of both tables in Excel cell notation.

Invalid or unavailable months exit 2, blocked access 4, network failures 5
and unusable or inconsistent tables 6.
