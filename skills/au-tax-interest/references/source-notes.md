# Source notes

- Primary owner: Australian Taxation Office
- Primary source: https://www.ato.gov.au/tax-rates-and-codes/general-interest-charge-rates
- Data licence: [ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
- Declared outbound hosts: www.ato.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

Read one HTML page per lookup. Both schedules include one table per income
year with calendar quarters in descending order. At verification GIC
started July 1999 and SIC started April 2005. Use the printed quarter and
verify the income year caption, rate headings, percent units and continuity.
The fixture pages trim this to two income years. No paging. Total counts
all quarter rows and returned counts the verified selections. A malformed
quarter is flagged by table and row. Preserve continuity checks across
skipped rows. An unverified selected date, repeated quarter or gap fails.
An income year lookup returns only the published, verified quarters.

Flag a schedule ending before today or updated more than 120 days ago.
Missing coverage or invalid date exits 2, unavailable time zone 3,
blocking or rate limiting 4, network failure 5 and changed data 6.
