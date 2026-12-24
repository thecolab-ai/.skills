# Source notes

- Primary owner: Translink, Queensland Department of Transport and Main Roads
- Primary source: https://www.data.qld.gov.au/dataset/translink-monthly-performance-data
- Data licence: Creative Commons Attribution 3.0 Australia
- Declared outbound hosts: www.data.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The catalogue lists direct CSV downloads and retired reports. Read only
the six monthly files identified in the CLI. The portal modification date
can be later than the final month in a download. Use Month-Year in the
rows. Archive file sizes can lag the direct files too.

Require complete month sequences, the verified minimum number of months
per file, expected series, a final newline and no repeated months within a
series. The shared fetcher checks declared transport lengths. No datastore
or paginated API requests. The offline fixtures retain the latest month
of each file at verification and use a reduced minimum for that sample.

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.

The portal redirects each download to its file store under the same resource ID and
file name. Any other destination exits 6.
