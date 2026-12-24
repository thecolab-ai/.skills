# Source notes

- Primary owner: Department of Transport and Planning, Victoria
- Primary source: https://opendata.transport.vic.gov.au/dataset/annual-metropolitan-train-station-patronage-station-entries
- Data licence: CC BY 4.0
- Declared outbound hosts: opendata.transport.vic.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Query CKAN package_show for the selected annual series. Match the
title, July–June reporting dates and financial year in the downloaded
CSV. latest_data is the end of the selected period. latest_available
identifies the most recent catalogue year. The published byte size
is checked before parsing. No paging is needed.

Coordinates are DTP's GPS longitude and latitude, treated as WGS84.
Daily averages keep DTP field names. The latest regional and metro
resources have different coverage at Southern Cross, even though
both have an entry for the station. No station totals are combined.

Fixtures include four selected stations per file and trimmed catalogue
metadata from DTP (CC BY 4.0). The offline tests set the resource length
to match each trimmed CSV. Run scripts/test_contract.py for missing
fields, time periods, spatial output and network failures. The live
check in scripts/smoke_test.py reads the latest metro file.

An unmatched station, area or year exits 2. A complete release with no
stations, or a catalogue that states no releases, succeeds with no results
and leaves station entries unknown.

The open data portal’s robots.txt excludes search and filter queries such as ?q= and ?tags=. These lookups use dataset and resource URLs.
