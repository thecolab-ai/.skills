# Source notes

- Primary owner: Bank of New Zealand
- Primary source: https://www.bnz.co.nz/personal-banking/international/exchange-rates
- Data licence: © Bank of New Zealand, website terms apply
- Declared outbound hosts: www.bnz.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the public international payments page once. Compare the HTML tables
with the ForeignExchangeRatesTable data on the same page. Match ttbuy to
You receive and ttsell to You send. Ignore note and cheque fields.
Verify the five popular rates also match the 30 currency table. An empty
payment cell in both representations stays null. No paging.

BNZ may append PM to a 24-hour time such as 17:52PM. Reject skipped or ambiguous hours at
daylight saving transitions, and future stamps.
Business-day publication can leave older figures on holidays. Flag ages
over 24 hours. Preserve decimal strings. The fixture keeps the table
structure with synthetic timestamps, countries and rates in the test.
Checked the HTML labels, currency units, transaction limit and rates
against BNZ. No redistribution grant identified.

BNZ robots.txt excludes API, content and feed paths but permits this public exchange rates page.
