# Source notes

- Primary owner: NSW Department of Education
- Primary source: https://data.nsw.gov.au/data/dataset/nsw-education-school-intake-zones-catchment-areas-for-nsw-government-schools
- Data licence: Creative Commons Attribution (CC BY)
- Declared outbound hosts: data.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The [catalogue](https://data.nsw.gov.au/data/api/3/action/package_show?id=8b1e8161-7252-43d9-81ed-6311569cb1d7)
identifies a single [ZIP](https://data.nsw.gov.au/data/dataset/8b1e8161-7252-43d9-81ed-6311569cb1d7/resource/32d6f502-ddb1-45d9-b114-5e34ddfd33ac/download/catchments.zip).
Require the byte count and dates to agree. Compare temporal coverage
with the Sydney calendar (AEST or AEDT). Flag extracts over 45 days old
or from the prior year. Reject future dates. These are local thresholds. At verification the snapshot was stale.

Check all three shapefiles, indices and dBASE records in order. Layer
counts precede filtering. Total and returned count matching records,
including repeated IDs. There is no paging. Exclude grade flags N and
future values of zero. Blank ADD_DATE and PRIORITY become null. The
raw ADD_DATE is unrelated to the requested enrolment year.

The [EPSG 1150 transformation](https://epsg.io/4283-1150) approximates
GDA94 geographic degrees as WGS84 with a null shift. Reverse Esri ring
orientation for GeoJSON. Include shell and hole edges and exclude hole
interiors. A match anywhere returns the entire source feature.

Zero records require matching empty geometry, index and attribute tables.
Keep matches in other layers and report missing coverage as partial.
A miss in populated data, invalid arguments and over 50 matches exit 2. Missing Sydney
time zone data exits 3, blocks or rate limits 4, network failures 5 and
unverified data 6. The October 2026 fixture retains one polygon per layer
with reduced indices and headers, and selected catalogue fields, under the
department's Creative Commons Attribution licence.

NSW data robots.txt excludes /search/ and /search?, blocks named crawlers including GPTBot and ClaudeBot, and permits reference use but excludes AI training.
