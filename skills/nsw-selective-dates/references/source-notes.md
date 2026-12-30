# Source notes

- Primary owner: NSW Department of Education
- Primary source: https://education.nsw.gov.au/schooling/parents-and-carers/choosing-a-school-setting/selective-high-schools/application-process
- Data licence: © State of New South Wales (Department of Education), 2023. CC BY 4.0 with exclusions.
- Declared outbound hosts: education.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one public application process page. The two tabs' dated tables
are present in the HTML. No independent count or fixed refresh schedule.
Return the introductory notice paragraphs above the Apply button. Do not
follow that link. Append paragraphs from the separate late application
question when present. Retain the wording of both activities when they share
a cell. Ignore HTML comments and flag inline hidden rows, invalid dates
and duplicate activity labels within one program as partial.

Check that both tables refer to the same entry year, at most two calendar
years ahead. Check activity dates against that intake. Each program lists activities
chronologically. Withhold an isolated outlier if it is the only row that
can be removed to restore order. Otherwise withhold all rows involved
in conflicting pairs. The visible last update and
dcterms.modified must agree. Warn on updates over a year old and schedules with only past dates in Australia/Sydney.

The fixture keeps both notices and selected activities per table with
the application link removed. © State of New South Wales (Department of
Education), 2023. [Copyright terms](https://education.nsw.gov.au/rights-and-accountability/copyright).

An intake table without activity rows exits 6. Deadlines remain unknown.
