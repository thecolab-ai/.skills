# Source notes

- Primary owner: SkyBus
- Primary source: https://www.skybus.com.au/timetables/
- Data licence: SkyBus terms of use. No open licence identified.
- Declared outbound hosts: www.skybus.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the route page for its service ID, day selector, directional pickup
and drop-off lists and surrounding notes. The public timetable widget
uses /feed/timetable_ajax.php on the same host. A read-only GET with
fetch=ALL, max=ALL and all_stops=1 returns one matrix keyed by run and
stop ID. Require the exact request echo, including both endpoints and
day of week. The source supplies no separate total or update date.

Warn on expired validity. An empty run map has no verified no-service
meaning and fails verification. Reject dated selectors or unexpected
paging. Keep explicit blank stop times when at least one pickup and one
drop-off have times, as in Hobart during stop closures. Skip runs with
missing stop keys, malformed times or no timed pickup or drop-off. Exit 2 for
invalid arguments, 4 for access limits, 5 for connectivity or 6 for
unverifiable schedules. No tracking, ticket sales or journey search.

The offline fixture trims the Sunshine Wednesday selector, labels and
three runs. scripts/test_contract.py checks parsing and failures.
scripts/smoke_test.py also checks a live Melbourne Sunday timetable.
scripts/provenance.py supplies the common output envelopes.
