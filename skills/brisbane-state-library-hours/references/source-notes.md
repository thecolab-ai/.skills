# Source notes

- Primary owner: State Library of Queensland
- Primary source: https://www.slq.qld.gov.au/visit/opening-hours
- Data licence: © State of Queensland (State Library of Queensland). Website text CC BY 4.0.
- Declared outbound hosts: www.slq.qld.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

A single GET reads hours tables, excluding the dynamic daily display.
The seasonal table has one row of date headers in ordinary td cells.
Keep each date span together, with its corresponding hours in order.
A date can have both Saturday and Sunday wording. Missing seasonal or
regular sections trigger a warning. A missing public holiday or exception
table leaves the report unverified. No year is assigned to these labels.

The example rows use reduced website text from State Library of Queensland
under CC BY 4.0. The contract test supplies the remaining table structure.
