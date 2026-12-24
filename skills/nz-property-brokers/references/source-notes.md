# Source notes

- Primary owner: Property Brokers
- Primary source: https://www.propertybrokers.co.nz/property/residential/rent
- Data licence: Personal, non-commercial use unless explicitly authorised under https://www.propertybrokers.co.nz/termsofuse
- Declared outbound hosts: www.propertybrokers.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET uses the rental menu region path and optional page query. Reject site warnings and national fallback results even under a regional title. Decode and validate local rental paths before quoting non-ASCII characters. Verify the title, displayed range, card count and unique rental links. Pair the counts with the image alt labels, since garages can be omitted. Count discrepancies and unreadable or duplicate cards make the page partial. Return only verifiable cards. An unreadable range, truncated document or no usable cards fails the page. A later page HTTP 404 is treated as out of range. No date or refresh schedule appears on these cards.

The fixture keeps trimmed card markup with a substituted address, link and range. No advert copy, images, agent details or account data are bundled. Run scripts/test_contract.py offline and scripts/smoke_test.py for a live first page.
