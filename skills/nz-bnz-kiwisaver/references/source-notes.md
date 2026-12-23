# Source notes

- Primary owner: Bank of New Zealand
- Primary source: https://www.bnz.co.nz/personal-banking/kiwisaver/compare-kiwisaver-funds
- Data licence: © Bank of New Zealand, website terms apply
- Declared outbound hosts: www.bnz.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the fund-performance or interim-unit-prices-table RichTextTable on the comparison page. The first is a matrix of periods by fund and the second has one row per fund. Validate each set of names independently. No paging or date selection is offered.

The New Zealand source date comes from each table introduction. Missing and future dates fail. Flag price dates older than ten calendar days and performance dates older than 62 days as possibly stale. These are local warnings, not BNZ publication commitments.

JSON contains meta and results, with counts before and after the optional fund filter. Invalid input exits 2, a block or rate limit exits 4, an unavailable source exits 5 and changed data exits 6. Errors return empty results and an error object.
