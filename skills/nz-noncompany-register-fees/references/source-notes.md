# Source notes

- Primary owner: New Zealand Companies Office, MBIE
- Primary source: https://www.companiesoffice.govt.nz/all-registers/
- Data licence: CC BY 4.0, Ministry of Business, Innovation and Employment
- Declared outbound hosts: www.companiesoffice.govt.nz, is-register.companiesoffice.govt.nz, lp-register.companiesoffice.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

Six pages on three hosts, one per register, listed by `scripts/cli.py registers`.

Every fee table has a "Total incl GST" column, and the other headings vary. The building societies page does not say
whether its separate fee and levy columns include GST. The totals do say. The retirement villages page has four tables,
told apart by the heading above each.

The society late filing penalties (25 working days, then longer) are list items, not a table. If the page mentions
penalty fees but the amounts cannot be read, the answer is marked partial.

All 30 table rows and both penalties were read on 30 December 2026 and matched the pages. Pages were last changed
between 1 July 2022 and 25 May 2026 (`article:modified_time`). `latest_data` is the newest of these among the rows given.

A row with an amount that is not a dollar figure, "No fee" or "N/A" is left out, named and marked partial.

Each host's robots.txt asks for five seconds between requests, which the script keeps, and allows these pages.
