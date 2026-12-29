# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/dataset/f34892ca-3aa6-4536-94a7-f573e9ba4905/resource/8e9b4e2e-8427-4bfb-8852-2e31332ee28f/download/on-demand_patronage_statistics.csv
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Use the [catalogue](https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=on-demand-patronage)
for sizes and resource modification dates. Ignore retired extracts.
Check the full monthly CSV and [contract workbook](https://opendata.transport.nsw.gov.au/data/dataset/f34892ca-3aa6-4536-94a7-f573e9ba4905/resource/2fac4d1b-52fb-4ff1-9dc2-44c73a5b9dd8/download/contract-code-operator-and-contract-name-mapping_july2025.xlsx)
against their sizes and column headings. Match contract codes ignoring
case because R11 and R12 also occur in lowercase. Preserve CSV spelling.
The mapping has an optional updated label with no start date.

Fixtures trim the successful trip CSV and transcribe a subset of sheet 1.
The smoke test reconstructs the relevant worksheet and shared strings in
memory. No personal or workbook author metadata is retained.

Unreadable counts remain null. Warnings name the affected contract and month across the CSV, including outside the selected month.

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.
