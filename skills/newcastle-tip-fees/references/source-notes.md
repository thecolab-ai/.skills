# Summerhill source notes

- Primary owner: City of Newcastle
- Primary source: https://newcastle.nsw.gov.au/residents-and-community/waste-and-recycling/summerhill-waste-management-centre/fees-and-payment
- Data licence: No open licence identified. [Disclaimer](https://newcastle.nsw.gov.au/disclaimer)
- Declared outbound hosts: newcastle.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET reads the four tables on the fees and payment page. The full
Council fee register, linked disposal rules and PDF are outside scope.
The fixture trims selected fee rows, including a two-row item charge.
No customer details. The source uses dollar signs. AUD is assumed.

Report the printed year as latest_data. Check it against the Newcastle
financial year, including daylight saving. Reject missing footnotes,
changed columns, a different year or a truncated page. Some displayed
telephone numbers differ from their tel links. Flag these rows.

Count each waste entry once, including grouped item charges. Report
malformed and duplicate entries in skipped, and absent baseline labels
separately in missing_or_renamed. Either makes the response partial.
Use the printed heading (`waste_label`) to rank matches and identify
duplicates even when one price is unreadable. Keep the full
`waste_type` text for conditions and incidental matches.
Paging covers the entire HTML listing before any local filter.

Exit 2 means invalid input or no match. Exit 4 indicates blocking or
throttling, 5 a network failure and 6 an unverifiable schedule or an
inconclusive search in partial data.

Robots.txt excludes /search/ and /search? URLs, which this lookup does not use.
