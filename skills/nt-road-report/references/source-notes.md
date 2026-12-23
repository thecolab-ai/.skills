# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://roadreport.nt.gov.au/
- Data licence: NT Government copyright, limited reuse as linked in SKILL.md
- Declared outbound hosts: roadreport.nt.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [obstruction endpoint](https://roadreport.nt.gov.au/api/Obstruction/GetAll)
returns one array with no independent total or pagination. The CLI requires
a successful, non-empty response with distinct obstruction IDs and CURRENT
status. That is a source label. Check the listed start, end and update times.
A null end is unknown. A dash in a comment carries no detail.

`latest_data` is the maximum dateLastUpdated across the unfiltered feed.
Timestamps carry no source offset. The over-24-hours flag is a local age
check. Long-running vehicle restrictions can have much older timestamps.
The two coordinate pairs arrive latitude first and are reversed for output.

Invalid or unmatched filters exit 2, access blocks 4, network failures 5
and malformed or incomplete responses 6. No match is an unknown condition.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live lookup after fixture checks. Fixtures use selected facts from two
records with synthetic location labels and no original comment text.
