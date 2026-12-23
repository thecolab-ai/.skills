# Source notes

- Primary owner: Spotlight Australia
- Primary source: https://www.spotlightstores.com/en-au/store-finder
- Data licence: Personal non-commercial use only
- Declared outbound hosts: www.spotlightstores.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The [Australian store sitemap](https://www.spotlightstores.com/en-au/sitemap/store/store-sitemap.xml)
includes supplier entries with numeric IDs. Search selects state paths
with s-prefixed IDs. These still include some non-branch entries.
The hours lookup checks canonical URL, ID and Australian state in the
address. It reads all seven standard days and any special tables, which
can be split into two columns across the end of the year.

The tests use a reduced sitemap of factual URLs and dates and a synthetic
branch page following the observed table structure to avoid bundling
restricted page content.
