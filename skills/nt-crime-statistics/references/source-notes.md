# Source notes

- Primary owner: Northern Territory Government, Attorney-General’s
- Primary source: https://data.nt.gov.au/
- Data licence: Creative Commons Attribution
- Declared outbound hosts: data.nt.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The public HTML catalogue uses a title phrase filter and must list exactly one Current release. The CLI checks that the title agrees with the release address and page heading, verifies the CC BY declaration and matches the CSV resource ID to the published link. It checks the destination of every request. The HTML has no independent file size. The fetch helper checks HTTP Content-Length when supplied. The parser also requires a final newline. These checks cannot detect every missing row in an otherwise valid published file. For a populated release check that it covers every region-month from December 2023, with one extraction date, unique cells and valid counts. Invalid counts, repeated cells or unreadable involvement flags exclude the entire affected month, region and category. The catalogue must echo the requested title filter. An isolated malformed date or inconsistent category label excludes its affected group. Two distinct valid extraction dates fail verification, even if only one row differs. Quoted newlines belong to one CSV record. Two distinct area labels matching a single SA2 selection also fail verification. Unidentifiable rows leave the selection total unknown. Warn with CSV row numbers even for faults outside the selection. A changed roster, missing month, or multiple releases require review. The portal's [robots.txt](https://data.nt.gov.au/robots.txt) disallows /api/. The file itself has no paging.

Read the linked data quality statement for the provisional period and the release description for the SerPro break and ANZSOC change. The earlier police website snapshot can give different numbers. Preserve type labels, including spelling. Sum statistical areas within NT Balance unless selecting a single area, then group joint involvement cells by reporting region, category and type. `scripts/provenance.py` supplies the JSON envelope.

Fixture attribution to Attorney-General’s, Northern Territory, Current - NT Crime Statistics October 2026, sourced 23 December 2026, [dataset](https://data.nt.gov.au/dataset/current-nt-crime-statistics-october-2026). Creative Commons Attribution. Selected December 2023 rows only, with line endings normalised. Tests simulate catalogue pages and periods.

[robots.txt](https://data.nt.gov.au/robots.txt) sets `Crawl-Delay: 10`. The CLI waits 10 seconds between requests for the public HTML listing, release page and CSV. Wait at least 10 seconds between runs.
