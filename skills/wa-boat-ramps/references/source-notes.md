# Source notes

- Primary owner: Department of Transport, Western Australia
- Primary source: https://catalogue.data.wa.gov.au/dataset/boat-ramps
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: catalogue.data.wa.gov.au, public-services.slip.wa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [WA catalogue](https://catalogue.data.wa.gov.au/api/3/action/package_show?id=boat-ramps)
publishes the data update date as last_updated_on. Updates are infrequent.
The CLI warns after 90 days by its own convention, measured in AWST (UTC+8
year round). The catalogue's robots.txt returned HTML. The public SLIP
service returned 404 for robots.txt.

[Public Boat Ramps](https://public-services.slip.wa.gov.au/public/rest/services/SLIP_Public_Services/Infrastructure_and_Utilities/MapServer/48)
has three ArcGIS layers. On 23 December 2026 these contained 78 sealed (49),
111 unsealed (50) and two paddle craft (51) points. Each fits one query.
Check each against its count and reject transfer limits, unexpected primary
types, missing layers and duplicate object IDs. Sort and page locally.
IDs may change on refresh. The fixture contains two points per layer
retrieved that day under CC BY 4.0, attributed in SKILL.md.
