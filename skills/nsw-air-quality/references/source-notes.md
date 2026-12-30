# Source notes

- Primary owner: Air Quality NSW
- Primary source: https://www.airquality.nsw.gov.au/air-quality-in-my-area
- Data licence: CC BY 4.0, subject to NSW Crown requirements
- Declared outbound hosts: www.airquality.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The map's staticStationData URL serves one unpaged JSON array updated hourly.
Site_Id equal to Region_Id with null SiteType identifies a regional placeholder.
Compare the sets of marker and station region IDs to detect missing regions.
The feed publishes no expected station count. Paging complete means the entire
response was read and cannot establish that every physical monitor was included.

The [data explorer](https://www.airquality.nsw.gov.au/air-quality-data-services/data-explorer)
explains the AEST reporting clock. Date and Hour use hours 1 through 24.
The hour ending 24 is midnight at the beginning of the next day. The map
interface can display local daylight time. The CLI keeps the feed in AEST.
latest_data is the newest returned reporting hour, including stations whose
readings are missing. The three-hour warning threshold allows for publication lag.

Units follow the map's display rules for PM2.5, PM2.5d, PM10 and OZONE.
If the unit is unknown the CLI retains the pollutant name, withholds the
numeric reading and flags it incomplete. Values come directly from the feed
before display rounding. The fixture retains three stations and their markers.
