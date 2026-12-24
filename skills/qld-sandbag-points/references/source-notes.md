# Source notes

- Primary owner: QIT Plus via Queensland council disaster dashboards
- Primary source: https://dashboard.douglas.qld.gov.au/dashboard/imsEvac
- Data licence: Copyright 2018 QIT Plus IMS:V1. No open licence identified.
- Declared outbound hosts: dashboard.douglas.qld.gov.au, disaster.frasercoast.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The dashboard's public imsEvac collection can include other facilities.
Match buildingtype exactly and check council identity. Count exclusions
separately. A missing, empty, unrecognised sandbag category, duplicate ID,
bad geometry or new paging field fails the search. No independent total.
A feed timestamp over one hour old or more than five minutes ahead fails
a local freshness check. Individual lastupdated values are .NET epoch
milliseconds converted to UTC. The 24-hour age flag is a display caution,
not a council validity period. A dashboard label can outlast an activation.

Verified five Douglas and three Fraser Coast listings. Matched addresses
and notes for Mossman Showgrounds, Port Douglas and Maryborough Airport.
The fixture uses synthetic sites in the observed shape to avoid bundling
copyright material.
