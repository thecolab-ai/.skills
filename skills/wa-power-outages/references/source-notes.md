# Source notes

- Primary owner: Western Power
- Primary source: https://www.westernpower.com.au/api/corp/outage/all-outages
- Data licence: Western Power personal non-commercial use restrictions (see SKILL.md)
- Declared outbound hosts: www.westernpower.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read one unpaginated array from the public outage tracker. Filter locally to
`onMap: true`, then by area. Omit coordinates. `visible_events` and `returned`
count events before and after the area filter. `paging_complete` describes
the single response. No independent total or guaranteed refresh interval
is published. The source may omit events. `latest_data` is the newest update
among returned records. Keep the provider's raw `outageType` as `source_type`.
Do not infer progress or resolution from type codes or ID suffixes.

The local two-hour threshold sets `update_over_two_hours_old`.
`estimate_elapsed` means the supplied restoration time has passed.
Nulls are flagged as `restoration_time_unknown` or `customers_unknown`.

From this skill folder run `python3 scripts/test_contract.py` offline and
`python3 scripts/smoke_test.py` for one live check. The fixture retains the
tracker's field names and timestamp formats with synthetic values only.
`scripts/provenance.py` provides JSON envelopes.
