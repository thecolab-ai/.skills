# Source notes

- Primary owner: Dairy Australia
- Primary source: https://www.dairyaustralia.com.au/en/industry-reports/production-and-sales-statistics
- Data licence: Copyright Dairy Australia Limited
- Declared outbound hosts: www.dairyaustralia.com.au, assets.dairyaustralia.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the latest addition under Milk Production Reports and follow the
national year-to-date XLSX link under /api/public/content/. The page gives
the data month. A publication timestamp is unknown. A report more than
80 days past its final month end is flagged stale using Australia/Melbourne
calendar dates. That threshold is a skill heuristic.

Read the upper million-litre table of the single worksheet. Verify all
month and state labels, season, percentage changes, year-to-date sums
and national totals before filtering. The workbook must agree with the
page on the latest month. Changes to layout or season naming can stop
lookups, including at the July rollover. The page and worksheet fixture
retains structural labels only. Tests generate fictional production data.

See the [disclaimer](https://www.dairyaustralia.com.au/disclaimer) for
limits on use. A blocked or rate-limited fetch fails without substituting
older reports.
