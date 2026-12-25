# Source notes

- Primary owner: Te Matatini
- Primary source: https://www.tematatini.co.nz/the-festival/previous-and-future-festivals/
- Data licence: Copyright Te Matatini. https://www.tematatini.co.nz/terms-and-conditions/
- Declared outbound hosts: www.tematatini.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read year links in the festival navigation, then fetch the selected
year. Check the decade, final URL and festival heading. Keep the WINNERS
paragraph and one row per paragraph under INDIVIDUAL TROPHY WINNERS up
to the qualifying groups. Retain the text of headings and line breaks.
Some older pages put the placing and several groups on one line.

The festival year is the latest_data period in scripts/provenance.py.
There is no stated revision date or publication interval. Counts include
the overall block once. Paging refers to the selected result page only.
The fixture trims published group results and trophy headings from 2007
and the tied overall placing from 2023.

Invalid categories and unlisted years exit 2. Refusals exit 4, network
failures 5 and changed or incomplete results 6. Run scripts/test_contract.py
offline and scripts/smoke_test.py for live verification.

Robots.txt excludes /search/. The CLI reads archive and festival pages directly.
