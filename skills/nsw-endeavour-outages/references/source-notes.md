# Source notes

- Primary owner: Endeavour Energy
- Primary source: https://data.endeavourenergy.com.au/api/explore/v2.1/catalog/datasets/outagecustomerlive
- Data licence: Open Database License 1.0
- Declared outbound hosts: data.endeavourenergy.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The Endeavour Energy data portal advertises a 10-minute unplanned refresh
and 60-minute [planned refresh](https://data.endeavourenergy.com.au/api/explore/v2.1/catalog/datasets/plannedoutagecustomer).
Use the feed's common updated_at value. This text field has no offset.
The observed clock tracked UTC even during Sydney daylight saving. Compare
with UTC for freshness only, rejecting future times and warning on ages over 30 or
120 minutes respectively. Report the timestamp without a zone. The
operator cautions that actual supply can differ as crews work.

Read the Explore v2.1 records endpoint grouped by incident and area.
Order by incident ID, suburb and postcode. Grouped queries can return
`total_count` for just the current page. Check each count and continue
after a full 100 groups until a short or empty page. If the first count
exceeds the page size, require a stable overall total instead. Fail if
10,000 groups are reached without a confirmed end. Reject mixed update
times (even on groups missing an ID) and overlapping pages. No street names,
coordinates or individual customer row identifiers are requested.

Each area carries its grouped row count. If their sum differs from the
published incident-wide customer count, keep both and mark
`area_coverage_complete` false. A bad area, duplicate area or conflicting
status, cause or count invalidates that entire incident. Report skipped IDs or unidentifiable
group positions in `meta.skipped` and `skipped_count`. With omissions,
`complete` is false, `source_groups` counts all fetched groups and
`source_rows` counts the grouped source rows for retained incidents before
filtering, and `total_incidents` counts those incidents. Fail if no incident
survives or the requested area cannot be verified in a feed with skipped
incidents or incomplete area coverage. Area searches keep known matches,
but warn and set `complete` false if any incident has incomplete area
coverage, even when that incident is not among the matches.

Keep `outage_cause_sub` and the operator's offset-free `start_date_time`,
`end_date_time` and `est_restore_time` text. Treat blanks, None and
the epoch placeholder 1970-01-01 00:00 as missing. If one of these four
extra fields is malformed or disagrees across areas, withhold that field
and report it in `withheld_fields` and the warning. The `complete` flag
refers to incident coverage, not supplementary fields. Separately cached catalogue metadata
can lag this feed. Filter only after collecting all areas and emit one
record per incident. The single-premise dataset is outside scope.

The fixtures are reduced grouped exports from 23 and 29 December 2026.
scripts/test_contract.py runs offline. scripts/smoke_test.py also checks
the live unplanned feed. JSON envelopes use scripts/provenance.py. Blocked
and unavailable sources produce errors.

Endeavour Energy's robots.txt disallows general crawlers on /api/, including the records endpoint.
