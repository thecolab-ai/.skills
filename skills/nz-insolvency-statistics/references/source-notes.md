# Source notes

- Primary owner: Insolvency and Trustee Service
- Primary source: https://www.insolvency.govt.nz/about/statistics/insolvency-procedure-statistics
- Data licence: Crown copyright, limited personal or in-house reproduction
- Declared outbound hosts: www.insolvency.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The [monthly bankruptcy figures](https://www.insolvency.govt.nz/about/statistics/insolvency-procedure-statistics/monthly-bankruptcy-figures)
use a table per July start year. Match both July and January headings, allowing
two-digit years in the older tables. Keep the national rows including Total.
Only match High Court labels between Debtor applications and Sub-total.
The separate cumulative totals page is outside this series.

The [No Asset Procedure](https://www.insolvency.govt.nz/about/statistics/insolvency-procedure-statistics/no-asset-procedure-statistics)
and [Debt Repayment Order](https://www.insolvency.govt.nz/about/statistics/insolvency-procedure-statistics/debt-repayment-order-statistics)
tables pair Accepted and Rejected columns for each year. Older tables reverse
the year order. Match by label and verify month positions. The oldest NAP table
has a trailing empty column.

Require the page title and last update date. No fixed publication day is
assumed. A discrepancy flag preserves source inconsistencies, including
the bankruptcy Total in 2022–23 and DRO Rejected in 2017–18 at verification.
Fixtures trim the markup and replace counts and update dates with synthetic
values. [Reuse conditions](https://www.insolvency.govt.nz/copyright-privacy-policy-and-disclaimer).

Insolvency and Trustee Service robots.txt asks for five seconds between requests.
