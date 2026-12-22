# Source notes

- Primary owner: New Zealand Companies Office
- Primary source: https://app.companiesoffice.govt.nz/companies/app
- Declared outbound hosts: app.companiesoffice.govt.nz, www.companiesoffice.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-22

The skill is read-only unless its SKILL.md metadata explicitly declares mutations. Live results must retain source and retrieval-time context. A blocked, unavailable, or changed source is an explicit failure state, never an empty successful dataset.

## Company statistics

`stats` reads one 11 KB CSV, `monthly-company-statistics-since-2001.csv`, from the Companies Office website (CC BY 4.0).
It had 311 months to November 2026 when checked, and was last changed on 7 December 2026 (NZ time). The parser stops if a
column is renamed, a month is missing or repeated, or a value is not a count. Insolvency Service bankruptcy tables are
not included: that site allows only personal or in-house use.
