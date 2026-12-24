# Source notes

- Primary owner: Australian Taxation Office
- Primary source: https://data.gov.au/data/dataset/taxation-statistics-2023-24/resource/4db4ef74-bd3e-47d0-a56e-29659f812c8a
- Data licence: Creative Commons Attribution 2.5 Australia (see SKILL.md)
- Declared outbound hosts: data.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the 2023–24 edition's [XLSX](https://data.gov.au/data/dataset/faea4485-f407-457d-97f8-3f0822ccd654/resource/4db4ef74-bd3e-47d0-a56e-29659f812c8a/download/ts24individual08medianaveragetaxableincomestatepostcode.xlsx) directly.
Check the first sheet's title, edition and notes. Validate all 38 columns
and 2,332 unique postcode rows on the second sheet. Each year block
contains count, median and average. All three are na together if unavailable.
Northern Territory postcodes are numeric in the file.

The first two years have a joint minimum of 200 lodgments. Later years
require more than 200 lodgments for that year. From 2016–17 the calculation
includes reported zero values. PO box postcodes appear from 2017–18.

The fixture trims the ATO workbook to notes, headers and three postcode
rows, with formatting removed. Exit 2 for invalid or unknown selections,
4 for blocking or throttling, 5 for other network failures and 6 for
a changed or incomplete file.
