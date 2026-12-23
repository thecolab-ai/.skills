# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/council-cabs-schedule
- Data licence: © Brisbane City Council, CC BY 4.0 with exceptions
- Declared outbound hosts: data.brisbane.qld.gov.au, www.brisbane.qld.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read dataset metadata, a complete JSON export of the schedule fields
without geometry, then the [service page](https://www.brisbane.qld.gov.au/transport-and-parking/public-transport/council-cabs).
The portal does not specify a refresh interval. Compare records_count to
the export length and flag schedules older than one year. Check one-way
fares against the range on the service page. No stop times are inferred.
Both route entries and explicit See references count towards totals.

The service page has general rules and separate dated changes in information
banners. Preserve them in source order. The schedule modification time does
not date the notices. The fixtures retain a subset of the export, selected
metadata and the banner text without layout and tracking attributes. For
licence and attribution see [SKILL.md](../SKILL.md).

Exit 2 means invalid input or no match. Blocked requests return 4, network
errors 5 and changed pages or unverifiable data 6. A bad individual fare
or incomplete route is listed in skipped. A search with no verifiable match
in an incomplete export fails.
