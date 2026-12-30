# Source notes

- Primary owner: Booksellers Aotearoa New Zealand
- Primary source: https://www.booksellers.co.nz/news/nielsen-bookscan
- Data licence: Copyright NielsenIQ BookData
- Declared outbound hosts: www.booksellers.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Expect six labelled HTML tables, five positions each, in published order.
The week heading gives the data date. No pagination or archive is queried.
Count all 30 chart positions in `source_total`. Preserve the printed ranks.
Name missing positions, malformed rows, duplicate ranks and entries lacking
both title and ISBN in the warning. Reject ambiguous shortened tables or a changed row
layout across all charts. Treat missing, malformed or repeated ISBNs within
a chart as unknown. ISBN comparison ignores spaces and hyphens. Mark missing
or malformed prices unknown and warn by category and rank. Author and
publisher may be blank.

The fixture keeps minimal markup and factual fields from one row, with the
author replaced. The test fills out the tables with synthetic records.
Run scripts/test_contract.py offline and scripts/smoke_test.py live.
JSON failures use error_envelope. Exit 2 indicates input errors or a verified filter miss,
4 blocking or rate limits, 5 unavailability and 6 future or malformed data.

If skipped rows could hide a match in the requested charts, the lookup exits 6.
An omission confined to another chart still appears in the warning.
