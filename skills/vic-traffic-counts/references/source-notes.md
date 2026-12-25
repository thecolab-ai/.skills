# Source notes

- Primary owner: Department of Transport and Planning Victoria
- Primary source: https://opendata.transport.vic.gov.au/dataset/telemetry-traffic-counts-and-classification
- Data licence: CC BY 4.0
- Declared outbound hosts: opendata.transport.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

CKAN package_show lists the site CSV and monthly resources. Check the
directory DataStore count against the full response. Warn on directories
over 180 days old and latest lookups over 14 days old. These are client
freshness warnings. A monthly ZIP can be labelled CSV. Its DataStore preview
can contain only one day. The reporting end can be later than the last
included daily file. Read only the requested CSV in memory, check the ZIP
length and reject repeated bins at that site. Archive sizes are capped at
20 MB and daily files at 16 MB. An unmatched site or date exits 2. A site
directory that states a total of zero exits 0 with no results for `sites`.
A daily file with no rows or a catalogue with no monthly archives exits 6. Portal access challenges can occur.

Fixtures retain selected metadata, three site descriptions or nulls and
three bin rows from 19 December 2026. Tests adjust sizes for the sample.
