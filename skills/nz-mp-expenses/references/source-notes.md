# Source notes

- Primary owner: New Zealand Parliament
- Primary source: https://www.parliament.nz/en/mps-and-electorates/mps-expenses/
- Data licence: CC BY 4.0, https://www.parliament.nz/Copyright
- Declared outbound hosts: www.parliament.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

Requests: the index, the quarter's page, then its one `.xlsx` link under `/media/`. robots.txt allows
all paths. The index lists 70 disclosures from January 2009, `.xlsx` since July to September 2014.

Workbooks: the first sheet has a heading row with Party, Member, Accommodation and Travel, and a
second row that splits the last two. Columns have moved and been renamed several times, so they are
found by label. Internal cost centre columns before Party are ignored. All 49 `.xlsx` files published
to December 2026 were parsed: member totals agreed with the printed categories within rounding.
In July to September 2015 the printed grand total differs from the member rows by $3,778. Both are
returned as printed.

Party is printed on the first row of its group only. Party totals, the grand total and numbered notes
follow. A "check" row left by the publisher is ignored. Amounts are cached cell values: whole dollars
in recent files, cents in older ones.

Exit codes: 2 bad input, unknown party or a quarter without a workbook, 4 blocked, 5 unavailable,
6 changed layout or a row that cannot be read when it could be the answer.
