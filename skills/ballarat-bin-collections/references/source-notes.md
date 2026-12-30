# Source notes

- Primary owner: City of Ballarat
- Primary source: https://data.ballarat.vic.gov.au/explore/dataset/waste-collection-days/
- Data licence: CC BY 3.0 Australia
- Declared outbound hosts: data.ballarat.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Explore v2.1 dataset waste-collection-days is updated daily. The API returns
date-only strings. Read them as local dates, preserving the council's own
day and zone when available. Do not extrapolate dates from the zone.
The CLI checks the processing timestamp, then reads 100 records per page
in property number order. A changed total, repeated ID, more than 2,000
matches or a short page fails explicitly. A date before today or over
35 days away excludes that schedule from the results.
The age and date limits are local safeguards.

The portal compares literal names. The street query includes exact alternatives
for the council's spaced hyphens between place names and O' prefixes, such as
Ballarat - Carngham Road and O'Neil Street. The CLI checks returned names
locally. An unrelated street or suburb signals an unreliable filter. A
malformed record still counts towards the page offset and is identified by
position, keeping addresses and property numbers out of the output.

The fixture uses two CC BY 3.0 Australia schedules from the City of Ballarat
with fictional IDs and addresses. The offline contract test covers multiple
pages and local number matching. The smoke test also reads Sturt Street.
The live street search for Zzzzexample Road in Ballarat Central returned
the zero-count reply in empty.json. It exits 0 with service unknown.
Exit 2 indicates a local number miss or invalid input, 4 blocked or rate limited,
5 network error and 6 incomplete or changed data.

Ballarat robots.txt disallows /api/, including the dataset endpoint. Check that your use is permitted.
