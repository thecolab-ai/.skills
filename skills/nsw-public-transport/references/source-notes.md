# Source notes

- Primary owner: Transport for NSW
- Primary source: https://opendata.transport.nsw.gov.au/data/dataset/d1f68d4f-b778-44df-9823-cf2fa922e47f/resource/67974f14-01bf-47b7-bfa5-c7f2f8a950ca/download/full_greater_sydney_gtfs_static_0.zip
- Data licence: CC BY 4.0
- Declared outbound hosts: opendata.transport.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [catalogue](https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=timetables-complete-gtfs)
lists the complete static GTFS archive size. Each call checks that size
and requests the ZIP directory and selected member ranges, skipping the large
shapes table. The ZIP reader verifies the consumed members. A short response,
unrecognised layout or failed check is an error. There is no pagination.

The schedule rolls forward. `latest_data` is the overall calendar validity
span, not a single publication date. Individual timetables may end earlier.
The CLI applies weekday rules and calendar exceptions, excludes final and
no-pickup calls and joins notes by ID. Following the
[NSW release notes](https://opendata.transport.nsw.gov.au/sites/default/files/2023-08/TfNSW_GTFS_release_notes_V_4_3_20200819.pdf),
route exact_times 0 denotes frequency-based service. Either this or
timepoint 0 marks a call approximate.

An exception without an identifiable service can invalidate the requested
day. Withhold trips with repeated stop sequences, including conflicting
pickup flags or different stops at one sequence. A short row carrying a
duplicate ID makes the other copy ambiguous too.

The fixture selects stops and calls from the 23 December 2026 archive
(Transport for NSW, CC BY 4.0). Run scripts/test_contract.py offline for
range, exception, note, failure and spatial checks. scripts/smoke_test.py
also queries the current feed for Chatswood Station.

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.

The 27 December 2026 schedule had no calls for stop 207716 that Sunday.
`no-pickups.json` retains that stop and one active two-stop trip from the feed.
The [GTFS schedule reference](https://gtfs.org/documentation/schedule/reference/)
defines pickup exclusions and calendar exceptions.
