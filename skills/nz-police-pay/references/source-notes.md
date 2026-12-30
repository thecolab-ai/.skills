# Source notes

- Primary owner: New Zealand Police
- Primary source: https://www.newcops.govt.nz/about-the-job/pay-benefits
- Data licence: Copyright New Zealand Police. No open licence found.
- Declared outbound hosts: www.newcops.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

GET the public New Cops pay page. Its salary carousel is present in
one HTML response. No pagination or login. The salary FAQ links here.
The WebPage JSON-LD dateModified timestamp describes the whole page.
No rate date or fixed update cadence is specified.
The usual shifts list and leave paragraph are optional page-wide context.
Omit ambiguous or damaged benefits independently of the salary examples.
Leave figures are omitted if the public holiday qualification is missing.

The data-slide-number attribute repeats. Use the accessible slide label,
visible position, heading and component names together. Require the total
as printed and check that listed components agree. Skip unreadable stages
with a partial warning. Never compute an alternative package. The fixture
keeps trimmed slide markup with fictional durations, amounts and rates.

Exit 2 indicates bad input, 4 blocked or rate limited, 5 other network
failure and 6 changed page or unavailable requested stage. Copyright
New Zealand Police. See https://www.newcops.govt.nz/disclaimer for limits.

New Cops robots.txt excludes /search/ but allows the public pay page.
