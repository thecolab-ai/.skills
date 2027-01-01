# Source notes

- Primary owner: Ministry of Business, Innovation and Employment
- Primary source: https://kete-lbp.mbie.govt.nz/advanced-building-practitioner-search/
- Data licence: Crown copyright, subject to the register purpose restrictions
- Declared outbound hosts: kete-lbp.mbie.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one public GET response with all search fields, the Search button
value and includeall=true. Check echoed surname, number and any first name and town filters, the checked box,
four headers, Yes or No flag and unique practitioner links. Keep valid surname
rows when individual records are unreadable or duplicated. Reject multiple
matches for a number. The page has no stated total or visible pagination.
The skill does not fetch profiles, qualifications, contact details or history.

The generation stamp uses month/day/year and a 12-hour clock. Its timezone
is unspecified. Warn when over a day old and reject dates over a day ahead of UTC.
The register provides no record update date or schedule. Use only for the
purposes described on the linked search page.

Confirmed zero matches exit 0. Exit 2 covers invalid queries, 4 blocked or rate-limited requests,
5 unavailable sources and 6 changed or incomplete pages. The fixture
keeps trimmed table markup with synthetic names, places, flags and IDs.
