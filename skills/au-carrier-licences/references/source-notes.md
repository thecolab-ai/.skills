# Source notes

- Primary owner: Australian Communications and Media Authority
- Primary source: https://www.acma.gov.au/register-licensed-carriers
- Data licence: Australian Communications and Media Authority © Commonwealth of Australia. CC BY 4.0 with exclusions.
- Declared outbound hosts: www.acma.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27
Two public GETs with no cache or pagination. Read the carrier table of
the [summary](https://www.acma.gov.au/register-carrier-licences-and-nominated-carrier-declarations)
separately from nominated declarations. Match the directory's four
sections and unique numbers against Active (Current), Surrendered and
Cancelled totals. At verification the respective counts were 336, 283,
41. A lag between sites can cause a temporary mismatch and exit 6.

Match each numeric identifier independently, including both ABNs in
licence 75. Licence dates use mixed formats. Preserve original text and blanks.
No fixed update frequency was identified. The 90-day caution is a
local check. Exit 2 invalid query or no match in a populated directory, 3 missing time zone,
4 blocked, 5 unavailable and 6 changed, incomplete or inconsistent data.

Four trimmed rows. Australian Communications and Media Authority
© Commonwealth of Australia. [Copyright](https://www.acma.gov.au/copyright-notice)
and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

A zero total for all licences ever granted is inconsistent with the published history and exits 6.

For a complete labelled ACN or ABN, match a whole identifier of the corresponding
length in a numeric or appropriately labelled field. Shorter labelled fragments
match only when the text occurs in the registration column. Notes can supply
additional names. Registered places use the same text matching as names.
Check raw row count and known status counts against the summary before
omitting unreadable rows or rows with duplicate licence numbers.
