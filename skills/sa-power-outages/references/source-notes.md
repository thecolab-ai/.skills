# Source notes

- Primary owner: SA Power Networks
- Primary source: https://outage.apps.sapowernetworks.com.au/Outages/GetPublicisedCurrentOutages
- Data licence: SA Power Networks reserves all rights. Reproduction requires permission.
- Declared outbound hosts: outage.apps.sapowernetworks.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The map uses GetPublicisedCurrentOutages for a single statewide response.
Require empty search criteria, the currentOutages array and lastUpdated,
which becomes meta.latest_data. total_events and returned count events
before and after filtering. There is no independent total or paging.
Reject future or older than 20 minute snapshots as a local freshness
check. Observed snapshots changed within minutes. Blocked requests,
duplicate jobs, changed formats, empty feeds and unknown filters fail.

The map uses isPaw as a maintenance flag. It treats the year-one sentinel
as an unknown estimatedRestoration. Return null for that time and its
estimate_elapsed flag. Treat the unzoned values as Adelaide wall times,
consistent with observed lastUpdated and retrieval times. Reject ambiguous
or nonexistent times at daylight saving transitions. Apply the map's
central suburb aliases for postcodes 5000 and 5006. Omit street details,
job identifiers, descriptive content and geometry.

scripts/test_contract.py tests offline. scripts/smoke_test.py adds one
live request. Output uses scripts/provenance.py.
