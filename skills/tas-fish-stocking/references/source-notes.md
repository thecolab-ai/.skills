# Source notes

- Primary owner: Inland Fisheries Service
- Primary source: https://www.ifs.tas.gov.au/fisheries/stocking/
- Declared outbound hosts: www.ifs.tas.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the numbered HTML page. Filtered requests first read the public water selector for an exact name and current ID. Verify the selected water, returned rows, seven headings, dates in day/month/year order and pagination links. The source lists ten releases per full page. A full table without pagination is ambiguous and fails. Small single pages omit pagination. No publication interval or overall update date is stated. Pages can shift between calls.

Exit 2 indicates invalid arguments or unknown water, 4 blocked or rate limited, 5 network failure and 6 changed or unverifiable data. An invalid page may cause a fetch or verification error. Inspect `error.message` and any `retry_after`.

The [government copyright notice](https://www.tas.gov.au/codi) restricts reproduction to attributed non-commercial use unless separately licensed. Fixture values are synthetic in trimmed table markup.
