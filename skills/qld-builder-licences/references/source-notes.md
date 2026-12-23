# Source notes

- Primary owner: Queensland Building and Construction Commission
- Primary source: https://www.data.qld.gov.au/api/3/action/package_show?id=qbcc-licensed-contractors-register
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: www.data.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [QBCC register](https://www.data.qld.gov.au/dataset/qbcc-licensed-contractors-register) specifies daily refreshes for all resources and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The resource description also says daily, although a resource metadata field says weekly. Use the daily cadence and fail if the CSV modification date is over two calendar days old or more than one day ahead of UTC. No zone is given.

Use the active_licensees.csv resource via CKAN DataStore only when marked complete. Despite its filename it includes suspended licences. The separate financial-year suspension and cancellation event lists cannot establish current status. In particular a suspension event may precede reinstatement.

Check the licence number or echoed full-text query, column list, offset, sort and exact row count. The first CSV sample matched the DataStore fields for records 19 and 68–71. The fixture keeps selected company fields and page metadata. The portal robots file disallows /api/.
