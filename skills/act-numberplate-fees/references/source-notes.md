# Source notes

- Primary owner: Access Canberra © Australian Capital Territory
- Primary source: https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/numberplate-fees
- Data licence: CC BY 4.0
- Declared outbound hosts: www.accesscanberra.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public, unpaged response contains eight numberplate fee tables. No
structured export identified. latest_data is the schedule as-at date.
Require the most recent 1 July in Canberra (Australia/Sydney) as a freshness
check. The publisher warns that fees can change without notice.

The trimmed fixture selects the credited 2026 fee tables, removes presentation
attributes and normalises whitespace. Check all headings and column references
before local filtering. total includes skipped entries. Duplicate, hidden
or damaged rows are named and withheld. A requested group without a verified
entry fails closed. Missing entries cannot establish a nil fee.

Exit 2 indicates invalid arguments, 3 missing time zone data, 4 blocked or
rate limited, 5 network failure and 6 changed or future-dated data.

Access Canberra robots.txt asks for at least 20 seconds between requests.
