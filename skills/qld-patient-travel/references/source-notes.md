# Source notes

- Primary owner: Queensland Government
- Primary source: https://www.qld.gov.au/health/services/travel/subsidies/ptss-subsidies
- Data licence: © The State of Queensland 2026, CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.qld.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the travel and accommodation sections of a single HTML page.
Check section titles, columns, amount units, source update and surrounding
conditions. The page states no separate rate start date. No assumed refresh
interval or cache. Warn when the page is over one year old.

The travel section uses different language above and below the same distance
to the transport terminal. Keep both statements together. The main table
gives the reimbursement basis for a commercial fare without a fixed amount.
The accommodation rates use a nightly basis. Personal examples, booking
instructions, repatriation and general scheme eligibility are outside scope.
The [PTSS FAQ](https://www.qld.gov.au/health/services/travel/subsidies/faq)
was used to check the mileage and nightly figures.

The fixture keeps both published tables and selected rules. Missing shared
conditions or pagination fail verification. Only plain rate rows with optional cell header
references are verified. Rows with extra styling, hidden amounts or
footnote markup yield partial results when other verified rows remain. No independent total is given.

Hidden or struck-out shared conditions and table containers prevent verification
of the requested data. The site's expandable accordion panels use
`hidden="until-found"` and can be opened to read both tables.
