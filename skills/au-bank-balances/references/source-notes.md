# Source notes

- Primary owner: Australian Prudential Regulation Authority
- Primary source: https://www.apra.gov.au/news-and-publications/monthly-authorised-deposit-taking-institution-statistics
- Data licence: APRA workbook Notes, CC BY 3.0 Australia
- Declared outbound hosts: www.apra.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Select the monthly XLSX by filename and title. Exclude the historical
back-series. Require agreement with both table dates and the next edition
label. The subsequent release date comes from APRA rather than an assumed
monthly interval.

Verify the units, headers and Total rows, compare sector sums down each
column against the published totals allowing for rounding to AUD 0.1
million, then join by institution. APRA Notes define blanks as uncollected.
Some intra-group loan cells are blank. That column is outside the lookup.
The data exclude consolidated group operations as described in the
Explanatory notes.

The October 2026 fixture contains a trimmed release link and three rows
per table plus their original headings and totals. The offline test builds
a miniature workbook and replaces the total rows with sums for the three
institutions. Source © APRA, Monthly Authorised Deposit-taking Institution
Statistics, 30 November 2026, [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).

Exit 2 invalid or unmatched institution, 3 missing time zone, 4 blocked
or rate limited, 5 network failure, 6 changed or incomplete source.

APRA robots.txt excludes /search/ and /search? paths, which this command avoids.
