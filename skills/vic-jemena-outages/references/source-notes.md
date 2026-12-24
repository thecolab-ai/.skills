# Source notes

- Primary owner: Jemena
- Primary source: https://poweroutages.jemena.com.au/data/all-outages.json
- Data licence: Jemena personal non-commercial use only, subject to terms of use.
- Declared outbound hosts: poweroutages.jemena.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The map reads a single JSON array. It renders a marker for each eligible
top-level event or History group. Historical groups use the area properties
startTime, restoreTime and customersOff where present. Keep the published
event time strings, with a UTC event_updated_at for each group. Exclude
entries without marker locations and never output coordinates, streets
or internal IDs. LastUpdatedTime may be shared across the map. It cannot date individual changes. Use its explicit
offset or Z where present. Offset-free updates align with Melbourne
restoration times. Interpreting them as local is an assumption. Check
each independently against retrieval time, rejecting future updates and
warning on updates older than 20 minutes. The threshold is a local check. Report
the latest visible update before suburb filtering.

total_groups counts eligible map groups before filtering. returned counts
matches. The feed has no pagination or independent count. Skip duplicate event IDs,
invalid fields, inconsistent times and ambiguous or nonexistent Melbourne
times. Report the one-based event position and, for individual group errors,
group zero for the event itself or a one-based history index. These make the
response partial. Empty or unverifiable results and unavailable feeds are
errors. Null restored_at means no actual
restoration supplied for that group. For unresolved groups the map uses
EstimatedRestorationTime, falling back to PlannedEndTime. estimate_source
identifies the field used. Both returned fields are null when no time is
supplied or a group is already restored.

Run scripts/test_contract.py offline and scripts/smoke_test.py for one
live check. JSON envelopes use scripts/provenance.py.

The outage host returned HTTP 403 for robots.txt, so crawl rules are unknown.
