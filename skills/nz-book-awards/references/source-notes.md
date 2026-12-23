# Source notes

- Primary owner: New Zealand Book Awards Trust
- Primary source: https://nzbookawards.nz/new-zealand-book-awards/past-winners
- Data licence: No licence identified
- Declared outbound hosts: nzbookawards.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The second archive is https://nzbookawards.nz/new-zealand-book-awards-for-children-and-young-adults/past-winners.
Read the JSON data for the public year selector, without executing scripts.
Compare the buttons, years and event groups. Validate category and event
identity before filtering. The fixture retains one trimmed factual 2009
record. No independent total or update schedule is given. Treat the results
as historical records, with no inference about the current year's awards.

Run scripts/test_contract.py offline and scripts/smoke_test.py live. Exit 2
means missing year, no match or invalid input, 4 blocked or rate limited,
5 unavailable and 6 changed or incomplete archive. JSON uses error_envelope.
