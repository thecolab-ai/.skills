# Source notes

- Primary owner: Christchurch City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/MapServer/8
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the OpenData Road MapServer ParkingOffStreet point layer. Two bounded
requests (10 seconds, 2 MB each) compare the IDs returned with all features
in WGS84. At verification the layer had 112 records and a 2,000 feature cap.
An incomplete page, transfer limit or changed ID set is an error. Exit 2
indicates invalid input, 4 blocked or rate limited, 5 unavailable and 6
data validation failure. No login, cache or outbound operator link requests.

LastEditDate in epoch milliseconds becomes last_edited in UTC. The newest
edit anywhere in the inventory is meta.latest_data. Retrieval uses UTC.
older_than_year flags edits more than 365 days before retrieval, a display
warning only. The source supplies no price verification date. Missing or
negative counts become null, with negatives retained in invalid_source_counts.
TotalParkingSpaces is the council total. ServiceStatus describes a listing,
with no live information on whether the doors are open.

Fixture points 1 and 8 are trimmed from the layer above, © Christchurch
City Council, CC BY 4.0.
