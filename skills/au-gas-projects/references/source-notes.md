# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/GBB/GasBBFacilityDevelopments.csv
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Parse the entire CSV, keying each submission by development ID and effective
date. Select the most recent effective row as of retrieval, or the earliest
future one when no earlier version exists. Keep earlier names for searches
without filling blank fields. Preserve related facilities as source strings
because multiple IDs may share one cell. Normalize single-digit months.
See AEMO's [data submission guide, section 4.20](https://www.aemo.com.au/-/media/files/gas/natural_gas_services_bulletin_board/site-content/gbb-documents/guides-and-procedures/bb-data-submission-guide.pdf)
and [reports guide](https://www.aemo.com.au/-/media/files/gas/natural_gas_services_bulletin_board/site-content/gbb-documents/guides-and-procedures/guide-to-gas-bulletin-board-reports.pdf).

latest_data is the most recent effective date across the file excluding
future changes. The register supplies no independent issue date or row
count. paging_complete confirms one full CSV scan. file_rows counts
submissions, total counts IDs and returned counts filtered IDs.
The fixture keeps selected revisions for six IDs to exercise name changes,
cancellations, a null name, elapsed timing and a future effective date.
