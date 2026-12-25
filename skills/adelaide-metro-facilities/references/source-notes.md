# Source notes

- Primary owner: Adelaide Metro, Department for Infrastructure and Transport, South Australia
- Primary source: https://www.adelaidemetro.com.au/how-to-use-public-transport/retailers-and-facilities
- Data licence: CC BY 3.0 Australia, exclusions apply.
- Declared outbound hosts: www.adelaidemetro.com.au, search.adelaidemetro.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the public search JSON for the same collection, query, geo profile and form as the map. A fixed Adelaide origin orders the results. The user's filters stay local. Require the exact full result count, consecutive ranks and no next page. Exclude only the field header and source listing page. Search records include repeated locations and categories outside the supported filters. Dates are absent. Return map fields only.

The index LatLong string and the map's coordinate array both put latitude first. Reverse that for GeoJSON. Compare categories exactly as the map does. The variants RechargeMetroCards] and rechargeMetroCards are unverified and not counted as matches. Preserve other verified categories at these sites.

The fixture selects fields from five public map records and both non-location records, with ranks and summary counts adjusted. Source comparison used the finder’s GeoJSON response for Crafers, Fulham Gardens and Tea Tree Plaza.

The search host’s robots.txt disallows automated access under /s/, including this feed. Check permission before use.
