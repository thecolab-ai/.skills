# Four Square page structure

The [store finder](https://www.foursquare.co.nz/store-finder) renders store
cards and a separate regional link list in the same response. Both should
reference each branch once. The ID is the last component of the store link.

The site header can show a default store unrelated to the requested branch.
Use only the table labelled by `fsq-open-hours-title` on a page whose heading
and address match the directory. Times are local to the branch. A separate
holiday calendar, where linked, is outside this lookup.

The first row is marked Today. Each row must match its consecutive calendar date
in Pacific/Auckland. The lookup recognises weekdays, relative day labels and
the fixed dates for Christmas Eve, Christmas Day, Boxing Day, New Year's Eve,
New Year's Day and the day after New Year's Day. An unknown label or calendar
mismatch makes the schedule unavailable. The live probe reports this as
degraded source health. Malformed markup still fails the probe.

- Authentication: none
- Last verified: 2026-12-23
