# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://data.brisbane.qld.gov.au/explore/dataset/brisbane-city-council-events/
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: data.brisbane.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the [catalogue entry](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/brisbane-city-council-events)
and selected columns of the full JSON export. Two public GETs, no paging
or account. Check the daily update window, positive record count and unique
event links. The council extract itself is limited to the next 2,000 Trumba
events. The skill reports export completeness separately from calendar
coverage. It does not retrieve images or booking contact text.

Convert offset timestamps to Brisbane time before matching dates. Use
an exclusive end for durations. Council represents dates without times
as equal midnights or a midnight interval, including multi-day exhibitions.
A midnight start with an end at 00:10 is a timed session. Preserve the
formatted date string in all cases. Sessions sharing a title can have
different venues and links.

Fixtures are selected fields and rows from the 23 December 2026 snapshot,
with the metadata count adjusted to the sample. Brisbane City Council,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Run scripts/test_contract.py offline and scripts/smoke_test.py for those
checks and a live lookup. A verified empty extract exits 0 with no
results. Invalid filters or no match in a listed extract exit 2,
blocked or rate limited 4, network failure 5, invalid source schema or date 6.
