# Source notes

- Primary owner: ACMI
- Primary source: https://www.acmi.net.au/whats-on/
- Data licence: ACMI text CC BY unless otherwise indicated
- Declared outbound hosts: www.acmi.net.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the article links and displayed schedule paragraphs. Cross-check all
links against the ordered JSON-LD events. Withhold cards with unreadable
text, duplicate links or a mismatched event at the same position. Keep the
visible button labels without following the action links. Structured start and end dates
can span many sessions. Use the visible schedule. The CollectionPage
modification timestamp applies to the listing as a whole. Fail on missing
or mismatched listings, pagination or future updates.
Warn if the page update is over 60 days old.

Fixture trimmed from two ACMI event cards and structured data, 23 December
2026, CC BY. Run scripts/test_contract.py offline and scripts/smoke_test.py
for a live check. Observe the 10-second crawl delay between requests.

The www.acmi.net.au robots.txt requires 10 seconds between requests and excludes /api/ on that host.
