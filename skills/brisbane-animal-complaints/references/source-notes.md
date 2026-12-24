# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/animal-related-complaints
- Data licence: CC BY 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Fetch the quarter counts from the records endpoint and reconcile them
with the dataset record count. The selected quarter is a single JSON
export. Check its length and quarter indices before filtering. Warn when
processing was over 150 days ago or the newest report quarter is
more than two calendar quarters old. These checks also apply to historical queries.

The fixture contains selected 2026-Q3 rows. Test metadata and counts are
reduced to the sample. Missing names or unmatched suburbs give exit 2
when supplied as filters. No match cannot establish zero complaints.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
