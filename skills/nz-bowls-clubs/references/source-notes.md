# Source notes

- Primary owner: Bowls New Zealand
- Primary source: https://www.bowlsnewzealand.co.nz/play-bowls/find-a-club
- Data licence: Personal non-commercial use only. See https://www.bowlsnewzealand.co.nz/privacy-policy section 13.
- Declared outbound hosts: www.bowlsnewzealand.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the 100-card Webflow pages in order using next and previous links.
Require the same site publication timestamp throughout. A full page without
a next link, repeated clubs across pages, more than ten pages or blocked
responses fail the lookup. Count cards before filtering or skipping
malformed entries and duplicate links within a page.
Use the card's data-lat and data-lng attributes for map points. No refresh schedule is stated. Fixtures use trimmed
markup with fictional club data. No map tiles or external club sites fetched.
