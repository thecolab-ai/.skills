# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/animal-related-complaints
- Data licence: CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Fetch the quarter counts from the records endpoint and reconcile them
with the dataset record count. The selected quarter is a single JSON
export. Check its length and requested quarter before filtering locally.
Skip malformed rows and all occurrences of repeated indices. A filter
miss with skipped records is unverified and exits 6. Warn when
processing was over 150 days ago or the newest report quarter is
more than two calendar quarters old. These checks also apply to historical queries.

The fixture contains selected 2026-Q3 rows. Test metadata and counts are
reduced to the sample. Blank filters or unmatched labels give exit 2
when supplied as filters on a populated list. A verified empty catalogue exits 0. No match cannot establish zero complaints.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.

The empty.json fixture came from the [grouped records endpoint with an unmatched quarter](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/animal-related-complaints/records?group_by=quarter&select=quarter%2Ccount%28%2A%29+as+reports&limit=100&where=quarter%3D%22zzxqv%22) on 26 December 2026. The CLI also requires a visible dataset and a matching zero metadata count.
