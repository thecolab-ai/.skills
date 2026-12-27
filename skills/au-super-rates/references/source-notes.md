# Source notes

- Primary owner: Australian Taxation Office
- Primary source: https://www.ato.gov.au/tax-rates-and-codes/key-superannuation-rates-and-thresholds/super-guarantee
- Data licence: ATO copyright notice, see SKILL.md
- Declared outbound hosts: www.ato.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

The two ATO pages have independent update dates. Table 21 includes
a combined July 2002 to June 2013 percentage period. Tables 23 and 24
only list bases from 2021–22 to 2026–27 at verification. For earlier
years and the starting year of the open percentage period, allow
percentages alone, with `complete=false` and a base note. Never infer
an unpublished base or extend a percentage to an unlisted future year.

Read both all-age annual caps (tables 1.1 and 4) and the balance restriction.
Exclude the earlier age-specific rows. Table 6 supplies the separate
lifetime CGT cap. If Table 6 is missing, has changed columns or lacks
a unique verified amount, keep the annual caps and flag the null CGT
field. A changed lifetime condition on a quoted amount or a broken
required row for the requested year is an error.

Fixtures preserve the update stamps, basis, headers and recent rows, with
whitespace trimmed. Live checks covered both sides of the July 2026 base
change and the indexed 2026–27 caps. Invalid or absent years exit 2, missing
Sydney zone data 3, access blocks 4, network failures 5 and changed or
inconsistent tables 6.
