# Source notes

- Primary owner: New Zealand Youth Hostel Association
- Primary source: https://yha.co.nz/
- Data licence: Copyright New Zealand Youth Hostel Association. No open licence identified.
- Declared outbound hosts: yha.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public WordPress pages API returns rendered HTML. Request both island
parent IDs (1268 and 2034) with _envelope=1 to verify the response count
and page total before local filtering. Coverage is limited to direct child
pages of these directories. Reject additional pages, unknown URL patterns,
duplicate towns and unexpected details or facilities lists. The small
Nelson sample keeps one value per list and omits contact details.

No cache. Each page_modified is modified_gmt in UTC. latest_data is the
newest page edit among the matches. Changes can be unrelated to hostel
operations. No service update schedule is available. The homepage footer
does not state reuse terms beyond copyright. The published robots file
restricts the admin path. The pages API is outside that path.

A directory whose WordPress totals are zero exits 6, since WordPress answers the
same way when the parent pages have moved. Exit 2 indicates bad input or no match in a listed directory, 4 a blocked request, 5 a network
failure and 6 a changed or incomplete directory.
