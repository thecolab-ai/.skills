# InfoCouncil public indexes

- Source: https://orange.infocouncil.biz/
- Other indexes: https://georgesriver.infocouncil.biz/ and https://whitehorse.infocouncil.biz/
- Authentication: none
- Last verified: 2026-12-23

Use one GET of the selected index. Check the selected year, all months and
all committees before filtering the listing locally. The date and time
come from the Date column. Identify papers by column class since the
order differs. Preserve PDF labels, sizes and relative link targets
resolved against the council index. Never submit the archive form.

No separate record count was visible. Count table rows and reject
unexpected paging. Skip and identify inconsistent rows or links. Warn for a latest meeting
older than 90 days (a client freshness check). The selected year may
be the previous local year until new papers appear. All rows must
match the selected year. Headings alone cannot confirm the schedule.
Unmatched or invalid filters exit 2, access blocks 4, network failures
5 and incomplete tables 6.

The offline fixture reduces two Orange rows to factual fields with
only the selected options. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live Orange check.

A header-only grid with recognised columns and valid selections returns an empty list with the schedule unknown. Unreadable rows without any valid meeting exit 6.
