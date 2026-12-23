# Source notes

- Primary owner: Sydney Opera House
- Primary source: https://www.sydneyoperahouse.com/whats-on
- Data licence: Personal non-commercial use only
- Declared outbound hosts: www.sydneyoperahouse.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the public What's On date filter with the same day for both ends.
Check the returned date inputs before reading every card. Follow only
sequential pagination with the same dates, rebuilding URLs on the source
host. Reject incomplete grids and duplicate event links. The site's
robots.txt explicitly allows /whats-on.

The fixture keeps one calendar entry and date controls from 2 January
2027 with the layout trimmed. No images or promotional text.
Run scripts/test_contract.py offline and scripts/smoke_test.py for a live check.
