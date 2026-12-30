# Source notes

- Primary owner: Building Commission NSW
- Primary source: https://www.nsw.gov.au/departments-and-agencies/building-commission/register-of-building-work-orders
- Data licence: © State of New South Wales. CC BY 4.0 with exceptions.
- Declared outbound hosts: www.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The register configures its resource search through the page's Drupal
settings. Require the agency and four published category filters.
Reproduce the site's read-only JSON search at
`/api/v1/elasticsearch/prod_content/_search`. The POST body contains
only public directory filters and sorting. No user text leaves the CLI.

Read up to 500 records in one response. Require an exact hit count,
complete rows array, successful shards and no timeout. If the register
exceeds the bound, stop with an error. Repeated titles are legitimate.
Check notice URLs and numeric IDs for duplication.

The search maps title, summary, url and resource_date from the first
entry of each source field. The latter is a noon UTC date marker. It
matches the notice's Publication Date in Sydney, including across daylight
saving. File updates and document deadlines are separate. Unreadable
dates are unknown. No cache. The fixture uses trimmed response shapes,
with invented records to avoid including personal or address information.

The same response supplies `html_content`. Join the readable blocks in order as
`notice_text` and omit markup. On 27 December one of 145 notices had two blocks,
including the court decision in the second. Other notices include plan numbers
absent from their summaries. Missing or unfamiliar body content is unknown.
If no available field matches, report that notice as an omission in a text search.

A verified empty listing exits 0. No orders listed. Compliance is unknown.

On 26 December 2026 the public register query with an additional
Elasticsearch match_none filter returned tests/fixtures/empty.json.
The normal lookup keeps the published filters. A redirect of the JSON
POST can lose the body, so the search must finish at the API endpoint.
