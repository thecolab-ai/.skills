# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/learning/primary-and-secondary-students/school-term-dates-in-nt
- Data licence: Northern Territory Government copyright, fair dealing exceptions
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public page contains one table per year, including the collapsed
future years. No pagination or calendar file download is required.
The date comes from dcterms.modified. Its time zone is unspecified, so
only the date is reported. The page has no stated refresh schedule.

Check year labels, school exception, all four ordered rows, role labels,
weekdays and sequence. A separate Gunbalanya PDF link is returned only
when its label and target match the requested year. This lookup does
not verify the PDF contents.

The fixture uses factual date values from the 2027 table in synthetic
test markup. No source page, prose or calendar file is bundled.
Invalid or unpublished years exit 2, access refusals 4, connection faults
5 and unverifiable calendars 6. Run scripts/test_contract.py offline and
scripts/smoke_test.py for one live year.
