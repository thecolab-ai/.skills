# Source notes

- Primary owner: Energy Efficiency and Conservation Authority (EECA)
- Primary source: https://www.eeca.govt.nz/insights/data-tools/regional-heat-demand-database/
- Data licence: Creative Commons Attribution 4.0 New Zealand, stated on that page
- Declared outbound hosts: www.eeca.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How it is read

The page links one CSV of 18 KB. The link, the version, its release date and the sentence on when the data was collected are all read from the page each time.

Verified 2026-12-30: 145 region and sector rows, 14 regions, 17 sectors, 7 fuels, none unreadable. Version 3.0, released 12 August 2024.

## Traps

- The file starts with a UTF-8 byte order mark.
- 112 of the site and boiler counts are the text `≤2`.
- By-products is written "By Products" here, from the column name `ByProductsDemandGWh`.
- The fuel columns add up to the published total in every row but one: Northland education, 5.0697 GWh in total against 4.741 by fuel.
- Published figures are single-precision numbers, so 481 appears as 481.00003. They are passed on unchanged.
- EECA says it plans to maintain the database but gives no date for the next release.
- The interactive dashboard holds the same data and is not read.

robots.txt (checked 2026-12-30) allows the page and the file.
