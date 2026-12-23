# Source notes

- Primary owner: Adelaide Metro – Department for Infrastructure and Transport, South Australia
- Primary source: https://gtfs.adelaidemetro.com.au/v1/realtime/vehicle_positions/debug
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: gtfs.adelaidemetro.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read one complete [GTFS Realtime](https://gtfs.adelaidemetro.com.au/)
v1 vehicle_positions text snapshot. No paging. Use the header timestamp
for latest_data and the individual observation timestamps for positions.
The 90-second limit follows [GTFS best practices](https://gtfs.org/documentation/realtime/realtime-best-practices/).
Check both against retrieval, using Unix seconds. Report only scheduled
trip records of the observed shape. Vehicle labels are optional. Count and
identify skipped records with unexpected fields, invalid times or repeated
entity IDs (keep the first readable report). A truncated final message or
a non-empty feed with no readable reports fails the lookup. The regional
bounds guard against invalid positions such as zero coordinates.

The two-entity sample is trimmed from the 23 December 2026 Adelaide Metro
feed (CC BY 4.0 with exceptions). One entity has no occupancy field.
The offline tests check freshness, matching, changes and malformed inputs.
Live smoke checks feed age and counts even when a fresh FULL_DATASET
contains only the header. A missing, incomplete or stale header fails.
