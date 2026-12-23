# Source notes

- Primary owner: Australian Bureau of Statistics
- Primary source: https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/wage-price-index-australia/latest-release
- Data licence: ABS CC BY 4.0 with exceptions https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons
- Declared outbound hosts: www.abs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads all three tables. There is no paging. The original state
and industry charts put annual change first. The sector table gives
quarterly change first. Verify the footnotes, sector row groups,
reference and comparison quarters, headings, row sets and matching
original national values before filtering. The fixture retains those
tables and dates from the September 2026 release.

Exit 2 means invalid input or no match. Exit 3 indicates missing
Sydney zone data, 4 blocked or rate limited, 5 a fetch error and 6
changed or incomplete data. Never substitute contribution figures
for movements. Report the next release date if due.
