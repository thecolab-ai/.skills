# Source notes

- Primary owner: New Zealand Film Festival Trust
- Primary source: https://www.nziff.co.nz/archives/
- Data licence: Copyright New Zealand Film Festival Trust. No open licence found.
- Declared outbound hosts: www.nziff.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

GET the /archives/search/{keywords}/ path or a validated film key. Match
the echoed query and total against the archive cards. Preserve literal results
because hyphenated names can give different cards. Only a verified empty
search permits one retry with normalised punctuation. Broad
queries repeatedly returned exactly 100 hits. No refresh schedule known.
For film details, verify the Movie JSON-LD URL, name and dateModified
(latest_data) against the page identity. Use the visible title year,
directors, geography/language and duration. Verify the minute count
against the duration attribute. Archive paths may include a numeric
suffix or an nziff- prefix before the year. Search also returns
YYYY-autumn-events/archive/ links. Keep those under Autumn Events with
the programme year, outside the standalone NZIFF detail lookup.

The fixture trims a search card and film header with substitute credits.
Empty searches exit 0. Exit 2 indicates bad input or an invalid listing key, 4 blocked, 5 unavailable and 6
changed, incomplete or unsupported data.
