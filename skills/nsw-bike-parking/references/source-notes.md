# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/dataset/bike-parking
- Data licence: CC BY 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Select the Bike Sheds and Lockers XLSX by ID in CKAN. In December 2026
the resource description dated its data to October and the CSV still
dated from August. Warn about workbook periods older than 186 days as a
client freshness check. Verify byte length, the summary sheet relationship,
dimensions, headers and cached shed totals. No formulas are executed.
TSN and SITE_ID are summary identifiers, returned as strings where present.
No asset-detail lists are returned. Counts cover verified rows. The warning
identifies skipped rows. With skipped rows a missed lookup exits 6. The fixture retains the header and
four summary rows. Tests rebuild the required XML parts in memory.
