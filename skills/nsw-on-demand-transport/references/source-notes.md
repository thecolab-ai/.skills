# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/dataset/a5ecd906-ce73-484c-8cea-fa6fecfe368e/resource/e25092cc-67a1-469c-b57a-20793c259486/download/ondemand_gtfsflex.zip
- Data licence: CC BY 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The public On Demand GTFS-Flex ZIP is separate from the complete
static timetable. It has no pagination. Each call checks the published
validity period and uses the dated feed_version as latest_data. Check
the feed on each request as the publication interval may vary.

Apply calendar exceptions before matching the route or area. Join
the two stop_times rows for each trip to zone names or hub groups
and their member stops. Whitespace around the location_id header is
stripped. The Albury zone ID occurs twice with the same name. Only
names are used. Conflicting names exclude the affected trips. The
[NSW release notes](https://opendata.transport.nsw.gov.au/data/dataset/a5ecd906-ce73-484c-8cea-fa6fecfe368e/resource/63d0077c-0426-4df5-8406-78b2ac3fbf14/download/tfnsw_on_demand_release_notes_v2.0.pdf)
define booking type 1 notice in minutes. Require a common booking
rule at both ends and keep its message and optional phone_number intact.
Use the [GTFS trips field definitions](https://gtfs.org/documentation/schedule/reference/#tripstxt)
for wheelchair_accessible. Match operators using agency_name.

The fixture selects D200 and D22 with Christmas Day exceptions from
the 4 December 2026 feed (Transport for NSW, CC BY 4.0). Geometry,
phone numbers and unused fields are omitted. Run scripts/test_contract.py
offline for holiday, notice, missing reference and transport failures.
scripts/smoke_test.py also checks the current service day live.

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.

A complete feed with no active service for a known selection on a covered
day returns zero windows. A partial feed with no verified matches fails.
The offline check isolates service AA68 and its Christmas Day removal in
`flex.json`. See the [GTFS calendar exception rules](https://gtfs.org/documentation/schedule/reference/#calendar_datestxt).
