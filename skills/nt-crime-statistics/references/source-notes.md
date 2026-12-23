# Source notes

- Primary owner: Northern Territory Government, Attorney-General’s
- Primary source: https://data.nt.gov.au/
- Data licence: Creative Commons Attribution
- Declared outbound hosts: data.nt.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The public CKAN package search uses a title phrase filter and requires exactly one Current release. Verify the CC BY declaration, CSV host, path and byte count. Check that the release covers every region-month from December 2023, with one extraction date, unique cells and valid counts. A changed roster, missing month, or multiple releases require review. The portal's [robots.txt](https://data.nt.gov.au/robots.txt) disallows /api/. The file itself has no paging.

Read the linked data quality statement for the provisional period and the release description for the SerPro break and ANZSOC change. The earlier police website snapshot can give different numbers. Preserve type labels, including spelling. Sum statistical areas within NT Balance, then group joint involvement cells by reporting region, category and type. `scripts/provenance.py` supplies the JSON envelope.

Fixture attribution to Attorney-General’s, Northern Territory, Current - NT Crime Statistics October 2026, sourced 23 December 2026, [dataset](https://data.nt.gov.au/dataset/current-nt-crime-statistics-october-2026). Creative Commons Attribution. Selected December 2023 rows only, with line endings normalised. Tests simulate catalogue periods and byte counts.
