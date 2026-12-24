# Source notes

- Primary owner: Department for Energy and Mining, Government of South Australia
- Primary source: https://services.sarig.sa.gov.au/vector/mineral_tenements/wfs
- Data licence: Government of South Australia copyright, attribution required, restrictions apply
- Declared outbound hosts: services.sarig.sa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The Geological Survey of South Australia lists Mineral Tenements WFS.
Use WFS 2.0 GetFeature for the mineral_and_or_opal_exploration_licence
layer. Select only the requested attributes and geometry. Apply a numeric
tenement_number equality filter or a WGS84 bbox on the server. Request
EPSG:4326 and verify the returned CRS and longitude/latitude ranges.
Check that geometry envelopes overlap the search extent.

Require a single response with numberMatched, numberReturned, totalFeatures
and array size consistent. Request one group beyond the 50-record limit
to detect overbroad queries. Reject duplicates and warn on responses over a day
old. No refresh cadence assumed. Date fields are calendar dates with an
optional trailing Z. Keep them as dates. Adelaide observes daylight saving.
A bad optional field or polygon remains unknown on its own record.
Missing commodities also flag partial coverage. Only omitted licences
count as skipped. An absent renewal application date can be normal.
The sample mirrors the live response structure with invented licence
details and a synthetic polygon because reuse is restricted.

Exit 2 for input, no match or an overly broad box, 3 missing time zone,
4 blocked or limited, 5 network failure and 6 unverifiable responses.
