# Source notes

- Primary owner: Ausgrid
- Primary source: https://www.ausgrid.com.au/api/outages-map/outages/list?futureDayLimit=90
- Data licence: Ausgrid copyright or licensed material. See website disclaimer for reuse restrictions.
- Declared outbound hosts: www.ausgrid.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The Ausgrid public list fetches the JSON array with futureDayLimit=90.
Use that request directly. The initial rendered HTML and live data can
represent different refreshes. Do not mix their counts. There is no
paging or independent total. source_events counts the received array,
type_total counts planned or unplanned events before row checks and returned counts verified matches. For partial
lists, skipped_count and skipped include rejected rows across both types.
The cause and reason fields reproduce Cause and Reason separately, including
the planned work and the reason a job was cancelled where supplied.

Match Area names ignoring case. Omit streets, coordinates and internal
identifiers. The public list displays counts under 10 as a band. Never
return the underlying values. Require unique events and UTC timestamps.
Reject future updates. Warn when the newest verified WhenUpdated across both types
is older than two hours, which can reflect a quiet period. Check individual updated_at timestamps separately.

The CLI omits estimates for restored or cancelled work and skips a
delayed or extended schedule that could need a time adjustment.
An unmatched suburb is an input error. A populated feed can list no events of the requested type. A bare empty array leaves coverage unverified and exits 6.
Supply remains unknown. Blocked requests fail explicitly. Run scripts/test_contract.py
offline and scripts/smoke_test.py for one live check. JSON metadata uses
scripts/provenance.py.
