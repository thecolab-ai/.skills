# Source notes

- Primary owner: Adelaide Metro – Department for Infrastructure and Transport, South Australia
- Primary source: https://www.adelaidemetro.com.au/fares-and-passes/adelaide-metro-fares
- Data licence: CC BY 3.0 Australia with exceptions
- Declared outbound hosts: www.adelaidemetro.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one HTML page. No pagination or fixed publication schedule is given.
Use article:modified_time as a page timestamp. Keep the three travel period
rules per column from the common questions section, including Sunday
and public holiday qualifications. The regional table contains operator
notes and is excluded.

Verify the table headings, product lists, peak and off-peak header
references, combined cells and card fee footnotes. A renamed or removed
product requires fresh verification. The fixture retains the three
price tables and travel periods from the page marked 1 October 2026
(Adelaide Metro, CC BY 3.0 Australia), omitting surrounding markup and
styles. Run scripts/test_contract.py offline and scripts/smoke_test.py
for a live check.
