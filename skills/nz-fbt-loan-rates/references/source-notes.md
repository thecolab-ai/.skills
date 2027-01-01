# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/employing-staff/deductions-from-other-payments/fringe-benefit-tax/types/low-interest-loans/prescribed-interest-rates
- Data licence: Crown copyright, CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public HTML request reads the prescribed interest rates table,
change rules and page update. The first row has no end date. Consecutive readable
periods must abut and start on calendar quarter boundaries. Unreadable
periods are counted in `published` and named in `skipped_rows`. A date
inside an unreadable period gets a source error. Never fill gaps. Require
the history from January 2016 and at least the January 2027 announcement
seen at verification. A single row can cover several quarters. Preserve
printed decimal places and never divide percentage values by four.

Reject future page updates and warn on updates over 180 days old.
This threshold is a client safeguard. Exit 2 for invalid or out-of-range
dates, 4 for blocks or rate limits, 5 for network errors and 6 for changed,
incomplete data. Fixture excerpt © Crown copyright, Inland Revenue,
[CC BY 4.0](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright).
