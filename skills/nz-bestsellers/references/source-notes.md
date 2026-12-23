# Source notes

- Primary owner: Booksellers Aotearoa New Zealand
- Primary source: https://www.booksellers.co.nz/news/nielsen-bookscan
- Data licence: Copyright NielsenIQ BookData
- Declared outbound hosts: www.booksellers.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Expect six labelled HTML tables, five positions each, in published order.
The week heading gives the data date. No pagination or archive is queried.
Require rank, ISBN, title, author, publisher and a dollar price in each row.
Any structural failure invalidates the lookup before local filtering.

The fixture keeps minimal markup and factual fields from one row, with the
author replaced. The test fills out the tables with synthetic records.
Run scripts/test_contract.py offline and scripts/smoke_test.py live.
JSON failures use error_envelope. Exit 2 indicates input errors or no match,
4 blocking or rate limits, 5 unavailability and 6 stale or malformed data.
