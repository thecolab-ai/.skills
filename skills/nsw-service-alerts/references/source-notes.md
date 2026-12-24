# Source notes

- Primary owner: Transport for NSW
- Primary source: https://transportnsw.info/alerts
- Data licence: Transport for NSW copyright. Personal trip planning only.
- Declared outbound hosts: transportnsw.info
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the public alertsByMode widget in a single unfiltered GraphQL GET
to /api/graphql. The response has no page controls. Select lineInfo and
stopInfo, retaining the original line IDs to distinguish route variants.
Use timestamps.validity for the notice periods. An end year of 2500 or
later is displayed as unknown. Do not equate tags with stops served or
infer service status from the publication window.

The [website terms](https://transportnsw.info/about-us/terms-conditions-of-using-this-site)
restrict reuse. The fixture mirrors the selected fields with fictional
stops, lines, notices and times.
