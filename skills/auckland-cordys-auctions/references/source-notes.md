# Source notes

- Primary owner: Cordy's
- Primary source: https://www.cordys.co.nz/auctions/upcoming-auctions
- Data licence: Unknown. The calendar carries a copyright notice.
- Declared outbound hosts: www.cordys.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One request per command. Both calendar tabs are single HTML lists without a
published total or update timestamp. Count every card on the requested page.
Check the active tab and reject pagination. Interpret shared month and year
from the right end of the label and check both weekdays. A single day gives
equal first and last dates. Skip unreadable entries and dates inconsistent
with the selected tab. No dated sales means coverage cannot be verified.

Use scripts/test_contract.py for offline checks and scripts/smoke_test.py for
fixtures and one live request. scripts/provenance.py supplies JSON envelopes.
