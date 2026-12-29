# Online CDC Data API

- Source: https://api.apps1.nsw.gov.au/eplanning/data/v0/OnlineCDC
- Authentication: none
- Last verified: 2026-12-27

Use the public GET feed, with PageNumber, PageSize and filters as headers.
PlanningPortalApplicationNumber takes a list, here restricted to one CDC.
Check the returned number, date range or council and reject inconsistent
totals and short pages. The daily dataset can change during paging.
The partial flag covers pagination, skipped records and unreadable submission
or acceptance fields. The latter are listed in unreadable_fields. Skips identify
the portal number or page row. Conflicting filters, duplicate portal numbers
and wholly unreadable pages still fail.

Read ApplicationStatus independently of CDCAcceptedDisplay (acceptance_label), which can say
CDC Accepted while assessment continues. BuildingCodeClass and DevelopmentType
can both be missing. latest_data is the latest DateLastUpdated on this
page. Old dates are expected for historical records. Australia/Sydney
is used for today's date, conservatively falling back to UTC where zone
data is missing.

The fixture trims three Penrith records from the NSW Department of
Planning, Housing and Infrastructure (Creative Commons Attribution).
Run scripts/test_contract.py offline and scripts/smoke_test.py for a live
historical query. Invalid filters or pages past the end exit 2, access refusals
4, network failures 5 and inconsistent source data 6.

A verified empty application search exits 0 with `results: []`. A wholly unreadable page exits 6.
