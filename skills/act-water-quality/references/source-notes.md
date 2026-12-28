# Source notes

- Primary owner: ACT Government, City Services
- Primary source: https://www.cityservices.act.gov.au/public-land/public-spaces-and-facilities/waterways/water_quality_in_our_lakes_and_ponds
- Data licence: © ACT Government. Personal or internal non-commercial use in unaltered form only. Other use requires permission.
- Declared outbound hosts: www.cityservices.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One request reads all seven tables, with no paging. Respect the
[20-second crawl delay](https://www.cityservices.act.gov.au/robots.txt).
The CLI uses the status section's Last updated date in ACT calendar time
(Australia/Sydney, AEST or AEDT). The website modification date may differ.
`meta.latest_data` and `meta.stale` describe the human contact report.
After seven days this weekly in-season report is marked historical.
The separate dog table has null row dates and freshness.

Check total and matched counts. A missing group, changed contact headings
or future date is an error. Unreadable rows are identified by group, site
and position where possible. Blank cells are null. Report `meta.partial`,
`meta.skipped` and `meta.unknown`. Map links are not followed.

scripts/provenance.py supplies the envelope. Invalid inputs and no match
exit 2, blocks or rate limits 4, network failures 5 and source errors 6.
scripts/test_contract.py uses trimmed table markup with invented labels
and sites because of reuse restrictions. scripts/smoke_test.py runs those
checks before reading the live page.

A header-only table makes the report partial. Report the affected group and leave its conditions unknown. A complete dated report with all required headers and no site rows exits 0, as does a search for a listed group with an empty table. A missed search with skipped rows exits 6.
