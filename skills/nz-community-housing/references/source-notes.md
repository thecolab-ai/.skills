# Source notes

- Primary owner: Community Housing Regulatory Authority
- Primary source: https://www.chra.hud.govt.nz/about-chra/the-register
- Data licence: Crown copyright, CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.chra.hud.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

[CHRA](https://www.chra.hud.govt.nz/about-chra/about-the-chra-register)
maintains this register. Read the default page and filter locally. The HTML
shows no independent count. Compare the mobile and desktop name, link and
status fields. Require the five ordered performance columns and translate
each icon with the page's own legend. No assumption about refresh intervals.

Mark conflicting or unreadable provider rows as skipped and identify them
by position and organisation where possible. Fail if none can be verified.
Registration dates may use full English months, three-letter abbreviations
or Sept.

For a unique verified match, the optional detail GET follows only a same-register
provider link and requires matching organisation and status. Exclude board
members, contact details, maps, notices and history. Do not treat the operating
locations text as a list of properties or areas with vacancies.

Exit 6 includes an unmatched query with skipped rows.
Exit 2 covers verified misses, ambiguous detail or invalid queries, 4 blocked or
rate limited, 5 network failures and 6 changed, incomplete or conflicting data.
The fixture retains one trimmed organisation row, legend, headings and selected
organisation fields. Source © Crown, CHRA, CC BY 4.0.
