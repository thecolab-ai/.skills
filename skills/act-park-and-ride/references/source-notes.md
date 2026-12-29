# Source notes

- Primary owner: Transport Canberra, ACT Government
- Primary source: https://www.transport.act.gov.au/travel-options/bus/park-and-ride
- Data licence: ACT Government copyright, personal or internal non-commercial use only
- Declared outbound hosts: www.transport.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one HTML page. Match district controls to list IDs, compare unique
entries with the published count and preserve permit labels. The page
metadata uses DD-MM-YYYY. No live occupancy feed is queried.

The trimmed markup fixture uses example places and a corresponding
reduced count. It retains the district list structure and label syntax.

Transport Canberra robots.txt excludes /search and requests 20 seconds between page requests.
