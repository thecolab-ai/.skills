# Source notes

- Primary owner: Queensland Treasury
- Primary source: https://www.data.qld.gov.au/dataset/queensland-government-investment-portal-expenditure-data-consolidated-view
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: www.data.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Resolve an exact consolidated expenditure CSV through CKAN package_show.
The register includes older formats and two versions for 2020-21. Support
starts in 2021-22. Use datastore_search on the matching resource only,
ordered by _id, with exact count and offset checks. Each invocation reads
one page. Independent requests are not a snapshot. Recheck counts on
subsequent pages.

The fixture trims the package and Palm Island search to the relevant
columns and a single public organisation row. Counts are adjusted.
Source: Queensland Government Investment Portal via Treasury, CC BY 4.0.
The [data dictionary](https://www.data.qld.gov.au/dataset/b102c881-2c7f-484a-a8b6-b056fe318964/resource/80e06969-7193-4b94-a425-f52e27ece371)
describes the scope, assistance types and annual cash accounting basis.

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.

A search with no hits exits 0 with a zero `total`, on any page. A page past the end of
a populated search exits 2.
