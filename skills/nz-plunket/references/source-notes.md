# Source notes

- Primary owner: Whānau Āwhina Plunket
- Primary source: https://www.plunket.org.nz/plunket-near-me/
- Data licence: Personal use only without written permission.
- Declared outbound hosts: www.plunket.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23
Use locationFilters for the region label and value. The searchLocationNice
field follows the value slug and may differ from the picker label.
The map's search request without result_per_page returns the full
regional listing. Verify perPage is null, total matches all
results and links are unique. A blank heading and null group indicate an
ungrouped listing. A parent clinic's serviceTypes can refer
to associated groups, so search the actual titles, groups and addresses.
Use address text as displayed. Do not infer it from a map link.

The directory has no stated refresh date. A detail page can separately
announce holiday exceptions. Fixtures reproduce trimmed field shapes
with invented records to avoid redistributing restricted content.

A verified empty listing exits 0 and includes a coverage warning.

The empty fixture came from `search/?region=zznonexistentregion&page=1`
on 2026-12-26 UTC. This probe exercised the empty response format only.
The CLI still requires a region from locationFilters. Both endpoints
added a trailing slash and the search retained both parameters.
