# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/property/renting-out-residential-property/residential-rental-income-and-paying-tax-on-it/rules-for-working-out-rental-income-and-expenses/standard-cost-method-for-boarders-and-home-stay-students
- Data licence: © Crown copyright, Inland Revenue, CC BY 4.0 with exceptions
- Declared outbound hosts: www.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

- Short-stay source: https://www.ird.govt.nz/property/renting-out-residential-property/residential-rental-income-and-paying-tax-on-it/rules-for-working-out-rental-income-and-expenses/short-stay-standard-cost-for-renting-out-your-home-or-its-rooms

Each page has one set of annual amounts and a separate list of conditions.
Fixtures retain these sections, include cost examples and omit links and worked calculations.
The short-stay rate sentence shares a year and unit across both categories.
An unreadable amount is counted in `total` and named in `skipped_rows`.
No readable amount or an ambiguous year or unit is a source error. The parser
checks both the income-year pair and the words tying amounts to units and
host types. It rejects a March year end after the page update and warns on schedules over 480 days old. This local guard allows for publication after year end.
A page update can be later than the release of the rate.

Both pages are public and have no paging. An invalid command exits 2, a
block or rate limit exits 4, a network failure exits 5 and a changed page exits 6. JSON errors have empty results. Follow the Inland Revenue
copyright terms linked in SKILL.md when reusing the text.
