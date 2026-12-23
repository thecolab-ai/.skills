# City of Melbourne sensor records

The [dataset metadata](https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/on-street-parking-bay-sensors)
gives a two-minute update frequency and warns about relay outages. The CLI's
15-minute threshold is a conservative reporting convention. It checks
`lastupdated` per row. `meta.latest_data` is the maximum of that column on this
page. `status_timestamp` belongs to the reported presence state and may predate
many updates. Neither timestamp assures the sensor is functional.

The CLI copies status_description to reported_status, splits the point into
longitude and latitude and keeps missing zone_number values null. The fixture
is a two-row extract of zone 7981 from the City of Melbourne, CC BY 4.0.

Each request queries /records independently. An offset page can miss or repeat
sensors if the set changes. partial compares the returned count with total_count,
while paging_finished only indicates whether any later rows remain.
Errors use exit 2 for bad inputs or no recorded sensors, 4 for blocks or rate
limits, 5 for unavailable service and 6 for inconsistent or malformed pages.

- Authentication: none
- Last verified: 2026-12-23
