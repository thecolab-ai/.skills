# Source notes

- Primary owner: Ministry of Foreign Affairs and Trade (MFAT)
- Primary source: https://www.mfat.govt.nz/en/countries-and-regions/europe/ukraine/russian-invasion-of-ukraine/sanctions/russia-sanctions-register
- Data licence: CC BY 4.0
- Declared outbound hosts: www.mfat.govt.nz
- Access mode: public-download (one XLSX workbook linked from the page)
- Authentication: none
- Last verified: 2026-12-22 (register updated 10 December 2026)

## How it works

The page is read on every run for the workbook link and the words "updated 10 December 2026", which is the register
date. MFAT updates it when the regime changes, not on a schedule. The parsed workbook is cached for 24 hours in
`$XDG_CACHE_HOME/nz-sanctions/register.json` and ignored once the page date or link changes. If the page cannot be
read, the command fails; it does not fall back to the saved copy.

| Sheet | Records on 10 December 2026 |
|---|---|
| Russia Sanctions Register | 512 entities, 17 banks, 1,389 individuals, 7 general measures |
| Ships | 210, all with IMO numbers |
| Trade Measures | 924 |
| Trade Measures - Oil Price Cap | 36 |
| Exemptions | 21 |

## Traps handled

- **Product codes lose zeros.** Many are stored as numbers: `3.06` is 0306, `27.1` is 2710, `2801.3` is 2801.30 and
  `2402.1999999999998` is 2402.20. Each is restored and checked against the chapter column. A code that cannot be
  restored is listed in `meta.unreadable_codes` and the answer is marked incomplete.
- **"2710 (excl above)"** covers 2710 except the codes in earlier rows of the same sheet for the same measure and country.
  Those are kept in `excluded_codes`. If the exclusion is worded another way, or a row above cannot be read, the match says
  `may cover`. Other measures on the same code, such as the 2710 import prohibition, are unaffected.
- Exclusions inside a description ("excl. unbleached") are about goods, not codes, so they are flagged in `condition`.
- 10-digit codes end in a check letter (`7118.90.00.01K`). It is accepted and ignored; `meta.code_read_as` shows the digits used.
- The price-cap sheet is padded to a million empty rows. Reading stops after 5,000 empty rows in a row.
- Headings are found by name, not position. The main sheet's are on row 11.
- Dates are Excel day numbers. Birth dates may be text such as `dd/mm/1985` or `unknown`; those are kept as published.
- "Travel Ban" is blank for some entities. Blank is left out rather than shown as "no".

## Matching

Closest first: exact name or alias (ignoring words such as Limited, JSC and Corporation), first and last name, every
word found, start of a word, register name inside the name given, similar spelling. Names on the register are in Latin
letters, so input holding any other letter is refused rather than reported as no match. So is a ship number mixed with a name.

Two listed names have only two characters (`RT` and the alias `A7`). Text that short is answered only when it is exactly a
listed name or alias; otherwise it is refused, not reported as no match.

## People

Names, aliases, dates and places of birth, citizenships and descriptions are returned as MFAT publishes them. Where the
register holds a passport number, the result says so without printing it; check the register itself.

## Tests

`tests/fixtures/register-cells.json` holds real organisation, ship and trade rows. The two people in it are made up.
