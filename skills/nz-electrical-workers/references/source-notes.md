# Source notes

- Primary owner: Electrical Workers Registration Board
- Primary source: https://kete.mbie.govt.nz/EW/EWPRSearch/
- Data licence: MBIE copyright, register use restricted to the purposes listed on the search page
- Declared outbound hosts: kete.mbie.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Each lookup reads one public Kete page under EW/EWPRSearch/AEWPRSearch/. Use the public GET fields including blank values. Omitting blank fields caused template errors for number searches. Query values are visible in URLs, so keep searches and results private. No profile requests.

The parser checks echoed terms, the include-all checkbox, the five search columns and every practitioner link. The HTML table had no next link or independent result count. Both total and paging_complete are null. A generated timestamp in US month/day/year order more than one day behind UTC retrieval triggers a warning. More than one day ahead fails the check. It gives no record update date.

Confirmed absent results exit 0. Exit 2 covers invalid queries, 4 blocked requests, 5 network failures and 6 changed or incomplete responses. Fixtures retain trimmed HTML structure with synthetic names, links, numbers and values.
