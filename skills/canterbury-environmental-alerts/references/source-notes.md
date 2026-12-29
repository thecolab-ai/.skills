# Source notes

- Primary owner: Environment Canterbury
- Primary source: https://www.ecan.govt.nz/your-region/your-environment/complying-with-the-resource-management-act/current-environmental-incidents
- Data licence: Personal, informational and non-commercial use only. Other uses require written permission.
- Declared outbound hosts: www.ecan.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

The council publishes [river](https://www.ecan.govt.nz/your-region/your-environment/water/health-warnings/river-warnings) and [lake](https://www.ecan.govt.nz/your-region/your-environment/water/health-warnings/lake-warnings) warnings separately from incidents. The marine page did not expose a usable list. No update schedule is assumed.

Read only the selected HTML page. The council list blocks contain headings, subtitles, body paragraphs, quotations and links. Links are returned without fetching. Ignore the separate call-to-action block and a stray empty anchor in the river list. Reject unexpected headings, malformed empty lists, pagination and incomplete markup. The footer edit date is independent of bulletin dates.

When individual rows are unreadable, `meta.skipped_count` and `meta.skipped` identify omissions by section, position and available title. A filter with no readable match on a damaged list fails verification. Only an explicit empty notice verifies a section with zero bulletins.

[Copyright](https://www.ecan.govt.nz/info/copyright) belongs to the council or its licensors. The trimmed layout fixture uses substitute bulletin text and dates.

Environment Canterbury robots.txt excludes /search, which this lookup avoids.
