# Source notes

- Primary owner: Public Record Office Victoria
- Primary source: https://api.prov.vic.gov.au/search/query
- Data licence: CC BY-NC, non-commercial only
- Declared outbound hosts: api.prov.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

GET /search/query with wt=json, a quoted text phrase and fixed access and
IIIF filters following the [public API example](https://prov.vic.gov.au/about-us/our-blog/new-prov-public-api).
The API gives no index date or fixed refresh schedule here. Preserve the
catalogue date_range field unless marked not described or showing the
1753 or 3000 placeholder bounds. Treat these as unknown. Do not infer the
date an image was made. Years carry no time zone.

Check the echoed query, offset, number found, returned count and access
labels. The CLI accepts pages 1 through 1000. A search with zero
matches succeeds with no results. Exit 2 covers invalid searches
and pages past the last match, 4 blocked or rate limited, 5 unavailable and 6 changed or
incomplete results. API robots.txt returned 404 on a working connection.
