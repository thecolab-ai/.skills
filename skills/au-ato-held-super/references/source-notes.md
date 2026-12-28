# Source notes

- Primary owner: Australian Taxation Office
- Primary source: https://www.ato.gov.au/about-ato/research-and-statistics/in-detail/super-statistics/super-accounts-data/super-data-lost-unclaimed-multiple-accounts-and-consolidations/ato-held-super-usm-and-sha
- Data licence: © Australian Taxation Office for the Commonwealth of Australia. Reuse permitted without implied endorsement.
- Declared outbound hosts: www.ato.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET reads the ATO-held super page. The default uses tables 3a and 3b.
The four annual columns must agree across both tables. Match by category,
including the source's different age-65 labels. Preserve both strings as
`category` and `value_category`. The two Total rows include SHA despite
the Total USM captions.
If either figure for the requested year is missing or ambiguous, withhold
that category and name it in the skips. Check units across all four columns.

For `--matching`, use the financial year rows in 3c and 3e. Both report
USM only. Matched means linked to an individual's ATO record. A matched
account may still be held by the ATO. No totals are inferred.

Use the page update date for freshness and the headers for report years.
The parser expects an update after 30 June in the newest reporting year.
It rejects future dates and warns about pages older than 455 days (one annual cycle
with about a quarter for publication), checked in Australia/Sydney.

At verification the 2024 column in table 3a showed 6,778 thousand total
accounts and the separate overview table 1a showed 6,776 thousand.
The warning records that observation. No overview data is substituted.
The real fixture trims markup to the last update, tables 3a, 3b, 3c and 3e
and rounding notes. Source credit and reuse terms are in SKILL.md.
