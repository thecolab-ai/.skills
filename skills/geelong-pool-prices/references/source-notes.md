# Source notes

- Primary owner: City of Greater Geelong
- Primary source: https://app.geelongcity.vic.gov.au/leisurelink/visit/prices/article/item/8d49c6d6a254589.aspx
- Data licence: Council terms, personal or internal use only
- Declared outbound hosts: app.geelongcity.vic.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The six council pages linked in SKILL.md use one two-column table with
section headers spanning both columns. Parse the full table and the adjacent
concession notice. The page update date and the separate prices-valid-until
line must bracket the current Melbourne date. No rates are cached.
The sample uses trimmed markup with invented prices and conditions.

Exit 2 indicates invalid centre or input, 3 missing time zone, 4 blocked or
rate limited, 5 network failure and 6 changed, incomplete or expired data.
