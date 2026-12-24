# Source notes

- Primary owner: Transport for NSW
- Primary source: https://transportnsw.info/alerts
- Data licence: Transport for NSW copyright. Personal trip planning only.
- Declared outbound hosts: transportnsw.info
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The alerts page reads the unpaged widgets.infraAlerts list. Send a public
GraphQL GET to /api/graphql and retry once for an empty list. Count all
infrastructure entries, select liftsEscalators, match stops locally and
read timestamps.validity for the notice periods. A source end year of
2500 or later is shown as unknown. The feed has no overall update time.

The [website terms](https://transportnsw.info/about-us/terms-conditions-of-using-this-site)
restrict reuse. The fixture mirrors the selected fields with fictional
stops, notices and times.
