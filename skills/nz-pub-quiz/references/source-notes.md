# Source notes

- Primary owner: Believe It Or Not (Sky Network Television)
- Primary source: https://www.believeitornot.co.nz/findaquiz.html
- Data licence: © Sky Network Television. No open licence identified.
- Declared outbound hosts: www.believeitornot.co.nz, static.sky.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The finder loads one static JSON array per active region from
https://static.sky.co.nz/bion/ via appendItems. Read the directory first,
omit commented-out entries and require matching region targets. Only fetch
regions matching the chosen name. No embedded map or map credentials are needed.

Name, Suburb and Datetime supply the list. Address comes from the same
record used by the map. Retain the whole schedule, including frequencies.
The fixture trims directory markup and three Auckland records to public
venue facts. The arrays have no paging, source date or total. HTTP file
dates do not confirm schedule freshness. Check the directory on each run.

The directory prints Wanganui in its region label and Whanganui in street
addresses. Some files show a literal question mark in place of a letter or
apostrophe. Preserve the text and warn. For matching only, a question mark
before a possessive s can stand for an apostrophe. Other unknown letters
are left as printed. At verification the Plimmerton Boating Club entry
said last Thursday under Kapiti Coast and fourth Thursday under Wellington.

The footer credits Sky and links to https://www.sky.co.nz/terms-of-use.
That page showed no readable usage terms on verification. No general
licence was found for this directory.
