# Source notes

- Primary owner: Australian Government Department of Education
- Primary source: https://www.education.gov.au/early-childhood/about/data-and-reports/quarterly-reports
- Data licence: © Commonwealth of Australia, CC BY 4.0 with exclusions
- Declared outbound hosts: www.education.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One index and one report, without pagination or local caching. Check
the newest named quarter against the first report card, heading, page
date, table headers and linked chart titles. Reject future dates and warn on quarters ending over 210 days ago in Australia/Sydney to allow for
quarterly publication lag. The page date is the department's dcterms.date.
Read the two average hourly fee charts. Include the Fees paragraph’s
annual comparison only when the national total and previous quarter
label agree with the chart amount and same quarter the year before.

Match rows by label. The two national Centre Based Day Care observations
must agree if both are available. An unreadable row makes the result
partial even if its value is also present in the other chart.
Unknown filters exit 2, missing time zone data 3, blocks or rate limits
4, network failures 5 and unverifiable results 6.

The September 2026 fixtures retain quarterly links, dates, chart titles
and tables. Run scripts/test_contract.py for offline checks and
scripts/smoke_test.py to exercise the live charts.
