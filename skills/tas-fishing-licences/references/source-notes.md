# Source notes

- Primary owner: Tasmanian Inland Fisheries Service and Fishing Tasmania
- Primary source: https://www.ifs.tas.gov.au/the-rules/angling-licence
- Data licence: © State of Tasmania. See source-specific reuse terms below.
- Declared outbound hosts: www.ifs.tas.gov.au,fishing.tas.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23
Sea source [Fishing Tasmania](https://fishing.tas.gov.au/recreational-fishing/recreational-sea-fishing-licences)
is published by the Department of Natural Resources and Environment Tasmania.
Both sites link the [Tasmanian Government copyright notice](https://www.tas.gov.au/codi).
Non-commercial reproduction with attribution unless otherwise authorised.
The fixture retains the two table layouts with example categories and invented fees.

Single public GET per schedule, no paging or cache. Inland has five fee
tables and a season label. Use the printed August to July period. Marine
has one three-row fee table with a November to October validity statement.
Remove embedded zero-width spaces. Preserve charge text and exceptions.
Use Australia/Hobart dates to flag a schedule outside its licence year.
Neither page gives a reliable revision timestamp.

Exit 2 invalid schedule, 4 blocked, 5 unavailable, 6 changed or incomplete page.
