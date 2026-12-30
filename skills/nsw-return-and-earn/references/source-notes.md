# Source notes

- Primary owner: NSW Return and Earn
- Primary source: https://returnandearn.org.au/map
- Data licence: NSW EPA website terms. No open licence identified.
- Declared outbound hosts: returnandearn.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

A single public map request carries the returnPoints array split across
ordered script frames. Decode it as JSON without executing JavaScript.
Verify the following returnPointTypes boundary. Each point has a public
map link. No separate source count, revision date or refresh schedule
was found. Do not equate retrieval time with freshness.

Local paging repeats the map request. Total is the number matching before
paging. Source total includes all entries. Unsearchable records, including
addresses without readable postcodes for a postcode search, count as skipped.
Unknown fields on returned records also make the response partial.

The weekday isOpen flag controls the regular hours, even if a closed day
still has times. Use a second period only when enabled. Leave missing,
overlapping or ambiguous overnight periods unknown. For these days keep
printed times in unverified_periods, including midnight endings.
Ignore stale clocks on closed days.
Preserve redemptionPartnerTitle because it can limit a partner to printed
vouchers. Dated exceptions and text notices are distinct from weekly hours.
No cache or live machine status request. The fixture trims a single public listing.

[Website terms](https://returnandearn.org.au/terms-and-conditions)
cover information quality, external links and availability.

If unreadable points could hide the only match, the search exits 6.
