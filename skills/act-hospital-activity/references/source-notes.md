# Source notes

- Authentication: none
- Last verified: 2026-12-23

ACT Government [admitted patient activity](https://www.data.act.gov.au/d/crxv-vjeh)
and [performance](https://www.data.act.gov.au/d/6bf8-craa) use the portal unit
“Number”. The additional unit field distinguishes counts, patient days and
days for average overnight stays. See the [performance dashboard](https://www.act.gov.au/open/act-health-service-data-dashboard/admitted-patient-care-performance)
for methodology and the [ACT Health reporting convention for length of stay](https://www.act.gov.au/__data/assets/pdf_file/0004/2382880/QPR-Q1-19-20.pdf#page=26).
The CLI preserves the government's averages and territory totals.

Each download is checked against the row count and latest update. An oversized
or truncated table fails. A verified empty table is named in the note and its
figures are unknown. Verified rows from the other table are still returned.
If both are empty the CLI exits 6, as the portal can serve empty tables for a time
while it refreshes them. A month missing from one table while the other is
empty exits 6 too. Skips across either table and missing series in the selected month trigger partial results. A duplicate key
withholds both values. The fixture contains the August 2026 ACT totals.

Exit 2 indicates invalid filters or a month missing from populated tables, 3 missing time zone data,
4 blocking or rate limits, 5 network failure and 6 unverifiable source data, including a missing month
when some rows have no readable month.

The ACT data portal’s robots.txt asks for one second between requests.
