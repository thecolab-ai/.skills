# Source notes

- Primary owner: Parliament of Australia
- Primary source: https://www.aph.gov.au/Parliamentary_Business/Bills_Legislation/Bills_before_Parliament?ps=100
- Data licence: CC BY-NC-ND 4.0 with exceptions
- Declared outbound hosts: www.aph.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The official Bills before Parliament list defaults to the current
Parliament. Read up to ten pages of 100 results and check total, page
number and date filter across pages. Duplicate IDs or unreadable rows
make results partial. Missing optional sponsor or portfolio data is
common. The site may return a WAF block page even with HTTP 200.

Dates are Canberra calendar dates (Australia/Sydney). The introduction
filter end date is a search bound only. Reject a future bound and warn about one
more than a day old. Parliament provides no overall list update time.
The fixture uses the trimmed list structure with fictional entries due
to reuse restrictions.

Parliament’s robots.txt disallows these pages for named crawlers including GPTBot and ChatGPT-User.
