# Source notes

- Primary owner: Australian Renewable Energy Agency
- Primary source: https://arena.gov.au/projects/
- Data licence: Creative Commons Attribution 2.5 Australia except where noted
- Declared outbound hosts: arena.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

[Public project API](https://arena.gov.au/wp-json/wp/v2/projects) with a
restricted field list. The [terms](https://arena.gov.au/terms-of-use/) apply
to the three trimmed project records in the fixture. The sample simulates
the oldest-ID check and two data pages with a reduced page size.

The list is ordered by descending WordPress ID, 100 records per request.
Check the oldest ID separately, reject unordered IDs, premature short pages
or more than 20 pages. Count unreadable IDs by page and row. The last row
must still match the independently fetched oldest ID. The API does not provide a fixed snapshot. During
verification the API returned 840 projects while the site banner said 663.
No reason for the difference or publication schedule was established.

Use modified_gmt in UTC for each project. latest_data is the newest edit
among readable records across the catalogue. Warn after 90 days without
edits. ARENA amounts retain decimal precision as strings. Hunter Valley
Hydrogen Hub showed funding above project value on both API and site.
`--state` compares the API's single `state` label locally. The separate
`acf.primary_location.name` field can disagree with it, especially on
multi-site projects. Preserve both, without inferring one from the other.
A missing or unreadable primary location is null. It does not invalidate
the project's funding, dates or state classification.

Exit 2 for invalid input or no match, 4 blocked or rate limited, 5 network
failure, 6 changed data, incomplete paging or no match in a partial result.

ARENA robots.txt disallows GPTBot, CCBot and Google-Extended. Check that your use is permitted.
