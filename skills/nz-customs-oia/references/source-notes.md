# Source notes

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/information-releases-and-legislation/information-releases/official-information-act-requests
- Data licence: CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.customs.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The four document pages use the listing widget. Verify the archive heading
and read its public category IDs, including both IDs for General, before
requesting /api/listing/items with the widget’s Recent sort. The CLI
requests 500 items instead of 18 to cover the selected archive in one
call. It checks page number, page size, totalResults, descending publication
dates and distinct Customs media paths. Search uses the filename from
the validated media link, excluding the folder identifier. More than
500 results, a missing page or a wholly invalid list cause a schema error.
Skip malformed rows, future dates, unexpected file types and repeated
links, identifying them by title or filename and index position.

The API gives publication dates only. The index has no revision timestamp
or promised refresh schedule. Travel Movement OIAs is a separate annual
count page. No document is downloaded and no topic text goes to Customs.

The fixtures trim the General page to the heading and widget and keep the
first two records from its 23 December 2026 response, adjusting totalResults.
See SKILL.md for the Crown attribution and reuse terms.

A zero total with no archive rows returns an empty list with exit 0. Coverage remains unknown.
