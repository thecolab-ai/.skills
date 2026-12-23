# Source notes

- Primary owner: Ergon Energy Network
- Primary source: https://www.ergon.com.au/network/outages/outage-finder/outage-finder-text-view
- Data licence: Ergon Energy terms of use, no open licence identified
- Declared outbound hosts: www.ergon.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET contains rendered council sections, event details, paired
suburb and street blocks, filter options and a hiddenDate extraction time
in Unix seconds. Use that time for latest_data. The header counters are
JavaScript placeholders. Ignore those and the separate page-generation
time. Ergon reports a 15-minute refresh cycle that can be interrupted
during severe weather. Reject data older than 30 minutes or over two
minutes ahead. Older event start dates can still appear in a fresh list.

The CLI checks event identifiers and suburb attributes against display
text and reconciles council headings with the council options. It rejects
duplicate event IDs, incomplete fields and explicit next-page links.
The unfiltered page supplies no independent event total. Never claim
complete network coverage. Verification on 23 December included unplanned
outages only. Unrecognised event layouts fail the entire lookup.

Fixtures retain selected elements of the text view with invented data
due to reuse restrictions. Run scripts/test_contract.py offline and
scripts/smoke_test.py for those checks and one live request. Invalid input
or no match exits 2, blocked or rate limited 4, network failure 5, stale,
empty or invalid register 6.
