# Source notes

- Primary owner: New Zealand Parliament
- Primary source: https://www.parliament.nz/en/mps-and-electorates/member-eco-lease-disclosures/
- Data licence: CC BY 4.0, https://www.parliament.nz/Copyright
- Declared outbound hosts: www.parliament.nz
- Access mode: html
- Authentication: none
- Last verified: 2026-12-30

Requests: the index, then the disclosure page (all of them, one at a time, with `--all`). robots.txt
allows all paths. The index lists six disclosures: 30 September 2022, 30 June 2023, 31 March 2024 and
30 June 2024, 2025 and 2026. All were parsed with no row skipped. A PDF copy is linked as `pdf_url`.

The table has six columns. Offices shared by several members have merged address and relationship
cells, which are repeated for each member. Codes, "Note 1" and "*" are explained in paragraphs under
the table and returned beside the amount they belong to. The 2022 page has a second, two-column table
of members who had not returned the form. The page's own "As at" date must match the index.

Exit codes: 2 bad input or a date without a disclosure, 4 blocked, 5 unavailable, 6 changed layout or
an unreadable row that could be the answer.
