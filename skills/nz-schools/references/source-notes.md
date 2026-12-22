# Source notes

- Owner: New Zealand Ministry of Education
- Primary source: https://www.educationcounts.govt.nz/directories/list-of-nz-schools
- Documentation: https://www.educationcounts.govt.nz/directories/school-directory-api
- DataStore resource ID: `4b292323-9fcc-41f8-814b-3c7b19cf14b3`
- API host: `catalogue.data.govt.nz`
- Authentication: none
- Update cadence: nightly
- Last verified: 2026-12-22

The Education Counts API documentation identifies the exact data.govt.nz DataStore resource and
states that it is updated nightly. The CLI reads the resource metadata first, then the current
DataStore rows, so every result carries the published CSV URL and resource modification time.

The output includes official school identity, status, type, authority, location, region,
coordinates, enrolment-scheme indicator, Equity Index, roll date and indicative total roll. The
Ministry states that the indicative roll is an ENROL estimate and that the Equity Index is not a
quality measure; both caveats are emitted on every result. Ethnic sub-counts, principal names and
email addresses are intentionally not emitted by this initial connector.

Year-level bounds prefer the directory's literal `Lowest_Class` and `Highest_Class` fields, then
an explicit `Year N-M` range in `Org_Type`. When neither is published, the connector applies only
these canonical Ministry type definitions: `Contributing` = Years 1-6, `Full Primary` = Years 1-8,
and `Intermediate` = Years 7-8. Ambiguous types remain null rather than being guessed. Every record
includes `year_levels_provenance` naming the source field and whether a type mapping was applied.

`near` calculates great-circle distance only between user-supplied coordinates and the official
school coordinates. `changes` is deliberately limited to
opening dates represented in the current directory and does not claim to enumerate closures,
mergers or renames.

## Enrolment-zone file

- Page: https://www.educationcounts.govt.nz/data-services/school-enrolment-zones (updated through the year; the CLI finds the ZIP link here)
- Contents: a native MapInfo table (`.TAB`, `.DAT`, `.ID`, `.MAP`) on the NZTM2000 grid, plus a readme with the version date and a change list
- Version read on 22 December 2026: 26 November 2026, with 1,330 zones for 1,295 schools. 32 of them start after 22 December 2026, and 6 have no start date.
- On that day the directory listed 1,305 schools with an enrolment scheme, and 19 of those had no zone in the file.

The Ministry's page says the polygons lack "a high degree of spatial resolution" and shouldn't be used for spatial queries against datasets such as property boundaries. It also says the written description wins over the map. That is why the CLI reports the distance to the boundary and treats points near one as uncertain.

`scripts/mapinfo.py` reads only region objects. It stops if the file changes its projection, column types or object types, or if any point falls outside its zone's own bounds. It decoded all 1,330 zones. At 14 test points across the country its answers matched Eagle Technology's published copy, apart from Queen Elizabeth College, whose new zone the copy lacks.

Format details that differ from what you might expect:

- Large zones (type `0x2F`) use 32-bit point counts. Their polygon header takes 26 bytes, but the point offsets count it as 28.
- Coordinates run across chained 16 KB blocks.
- The readme's "Written Description only" list names schools whose description changed. Those schools can still have a mapped zone.
