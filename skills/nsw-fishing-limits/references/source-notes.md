# Source notes

- Primary owner: NSW Department of Primary Industries and Regional Development
- Primary source: https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/saltwater-bag-and-size-limits
- Data licence: State of NSW. CC BY 4.0 with exceptions.
- Declared outbound hosts: www.dpird.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One HTML page per water type. The freshwater page is
https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/freshwater-bag-and-size-limits.
Each has three tables, no paging and no independent row total. Check
titles, header cells, minimum observed lengths and body widths. A shared
cell connects the affected rows in one group. Matching any species cell
returns that group. The saltwater finfish table splits its Species heading
across a group and a member column.
Use the rendered grid. Some saltwater size cells refer to the species
heading in their HTML headers attributes.
The Dogfish heading row is blank in the two limit columns. Keep the specific rows underneath. The baitfish
heading excludes charter boat operators.

Rows joined by a shared cell are validated as one unit. A damaged row
or dam entry is listed by table, body row number and available name.
Every row withheld with a damaged group counts towards `skipped_count`.
Unrecognised table structure or missing shared notes fails the lookup.
A search without a verified match on partial tables exits 6.

Return the page's explanatory paragraphs and footnotes once each. Keep
the bait, size band and sex-specific lines in their source cells. Omit
images and navigation. Links to species profiles and selected official
references are taken from the page. No linked page or PDF is fetched.
The Dateline meta tag is the only month supplied.
Reject future datelines and warn on those over 12 calendar months old in NSW
(Australia/Sydney including daylight saving). This local guard cannot
establish currency.

Fixtures trim and reformat NSW DPIRD tables and shorten the surrounding
notes for parser checks (State of NSW, CC BY 4.0 with exceptions as linked
in SKILL.md). Run `python3 scripts/test_contract.py` offline and
`python3 scripts/smoke_test.py` live. Output uses scripts/provenance.py.
Exit 2 covers no match or bad input, 3 missing time zone, 4 blocked,
5 fetch failure and 6 changed or incomplete data.

DPIRD robots.txt allows the fishing pages used here but excludes some research pages and administrative URLs.
