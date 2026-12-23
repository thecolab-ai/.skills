# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/GSH/GSH_Daily_Trans_Summary/
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

[AEMO's GSH data page](https://www.aemo.com.au/energy-systems/gas/gas-supply-hub-gsh/data-gsh/daily-gsh-reports)
distinguishes trades executed from trades delivered. For physical gas
products see [Exchange Agreement, Schedule 4](https://www.aemo.com.au/-/media/Files/Gas/Gas_Supply_Hubs/Market_Operations/GSH-Exchange-Agreement.pdf).
Return prices and total quantity as decimal strings. Pass through delivery
dates and location labels without interpretation. The two WAL Days rows
seen on 23 December 2026 shared a start date and had different end dates.

Select the newest date and report serial in the unpaged directory.
Require the matching CSV, version, issue date, serial, complete row count
and trailer. The fixture trailer reflects the shortened file. Reject
reports over 26 hours old, non-gas or unrecognised products, repeated
location/product/date ranges and empty reports. latest_data is the issue
time, total counts summary rows before filtering and returned counts matches.
