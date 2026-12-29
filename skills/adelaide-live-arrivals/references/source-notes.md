# Source notes

- Primary owner: Adelaide Metro – Department for Infrastructure and Transport, South Australia
- Primary source: https://gtfs.adelaidemetro.com.au/v1/realtime/trip_updates/debug
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: gtfs.adelaidemetro.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the [public API](https://gtfs.adelaidemetro.com.au/) trip_updates
text representation. It is a single GTFS Realtime 1.0 full dataset,
with no paging. Each command makes one request. latest_data is the
header timestamp. The service date comes from TripDescriptor.start_date.
Convert absolute arrival and measurement times from
[Unix seconds](https://gtfs.org/documentation/realtime/reference/) with
the Adelaide time zone. Compare epochs so daylight saving folds are safe.

Require scheduled trips, ascending stop sequences, absolute arrival times
and the observed vehicle and update fields. Allow an initial 999 before
ordinary sequence numbers only if arrival times never decrease. A departure time alongside an
arrival is ignored. Skip the entire affected trip for unsupported updates
(including cancellations, skipped stops or departure-only calls) or stale
measurements. Flag both calls when ordinary arrivals reverse in stop order.
Keep identical updates once and skip conflicting entity or trip IDs.
Reject truncated messages and non-empty
feeds without any usable trips. When nothing matches, a skipped update that
names the requested stop or route, or names none, is an error. A fresh full dataset with no entities
represents zero trip updates. Feed and individual
trip freshness checks tolerate five seconds of forward clock skew and follow the 90-second limit in
[GTFS Realtime best practices](https://gtfs.org/documentation/realtime/realtime-best-practices/).
Coverage of scheduled trips is unknown even with a complete download.

The fixture selects two train entities from Adelaide Metro's 23 December
2026 feed (CC BY 4.0). Run scripts/test_contract.py offline for stale and
malformed records. scripts/smoke_test.py also checks the whole live
snapshot, including overnight feeds with no trip updates.

The GTFS host returned HTTP 403 for robots.txt, so crawler rules are unknown.
