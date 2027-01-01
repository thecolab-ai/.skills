# Source notes

- Primary owner: Big Street Bikers (Locky Dock)
- Primary source: https://www.lockydock.co.nz/locations
- CSV: https://docs.google.com/spreadsheets/d/1R9hJZnPVj-sexnTZB_TLq9GUE7b82T9Xxvr1LswE8YU/gviz/tq?tqx=out:csv&gid=796532406
- Declared outbound hosts: www.lockydock.co.nz,docs.google.com
- Data licence: No express directory licence found. See [reuse notes](../SKILL.md).
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Check the operator's public locations page still points to this sheet and
tab. Its spreadsheet identifier is public. Read the same unpaged Google
Visualization CSV as the directory and compare nonempty first-column
entries against the count(A) query. Count includes region and header
rows. No published refresh cadence or last update timestamp found.

The first header includes Auckland. Each later region occupies one row
followed by a repeated heading. Preserve separate sites with similar names.
Keep an address when coordinates are missing. Check points against mainland
NZ and nearby islands (33–48°S and 165–179.99°E). Unusable points remain
unmapped. No geocoding. Fixtures mirror the column format with sample sites.

Google Docs robots.txt allows the public spreadsheet path and asks for one second between requests.

A verified header-only CSV exits 0. A miss that could be due to skipped rows or missing search data exits 6.

On 26 December 2026, adding `where 1=0` to the public sheet queries
returned only the column headers for both the sites and count CSVs.
The count query with `tqx=out:json` returned status `ok`, a numeric
`count-A` column and an empty rows array. The three empty fixtures
preserve those replies. Request this extra confirmation only for a
header-only count. The earlier explicit numeric zero count also verifies
a header-only directory. Missing coordinates can also prevent a conclusive
map search.
