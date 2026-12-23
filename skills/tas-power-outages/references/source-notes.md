# Source notes

- Primary owner: TasNetworks
- Primary source: https://www.tasnetworks.com.au/outages
- Declared outbound hosts: www.tasnetworks.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The outage board makes one public GET to
[GetPowerOutages](https://www.tasnetworks.com.au/api/odata/GetPowerOutages).
It renders the entire array and filters it locally. No update cadence is
stated. TasNetworks retains copyright. The fixture uses substitute examples
in the observed format.

`listed` counts notices before filtering, `returned` counts matches and
`spatially_excluded_unknown` counts notices without a centre after text filters
when a bounding box is applied. Counts refer to notices, not unique customers.
`customer_count` is null for non-numeric customer text. Preserve
`customersAffected` verbatim. Ignore the board's sorting value.

`latest_data` is the latest modification across the board before filtering.
Creation and modification are notice timestamps, not outage start or end.
Retrieval time is UTC. An empty array leaves coverage unknown and gives
a source error (6), as do missing fields and duplicate message IDs.
No matching notice gives 2. Blocked requests give 4 and network failures 5.
