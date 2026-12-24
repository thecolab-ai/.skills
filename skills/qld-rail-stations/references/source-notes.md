# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/explore/dataset/railway-station-facilities/
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Fetch the [catalogue](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/railway-station-facilities)
and its full `/exports/json` file. Validate the publisher's record count,
station uniqueness, required fields and weekly update window in Brisbane
time. Warn past the due date or after seven days. Neither file needs pagination.

Keep `stdet` alongside `ohours`, `adhours` and `ahrnote`. The catalogue
labels `adhours` as After Dark Hours, but it contains dated changes and
closures. Preserve the source text without interpreting it. Use the
published `facility` array. Treat empty lists and blank optional text as unknown. Report
unreadable stations by export position. A literal zero car bay count differs from a missing count.

Fixtures are extracts of the 21 December 2026 files © Brisbane City Council,
CC BY 4.0, reduced to four stations and selected fields with the metadata
count adjusted. The CLI renames fields, filters and formats the directory.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
