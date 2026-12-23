# Four Square page structure

The [store finder](https://www.foursquare.co.nz/store-finder) renders store
cards and a separate regional link list in the same response. Both should
reference each branch once. The ID is the last component of the store link.

The site header can show a default store unrelated to the requested branch.
Use only the table labelled by `fsq-open-hours-title` on a page whose heading
and address match the directory. Times are local to the branch. A separate
holiday calendar, where linked, is outside this lookup.

On Christmas Eve 2026 in New Zealand, Bluff's table omitted Christmas Eve and
marked Christmas Day as Today. It placed New Year's Eve at either end of the
table. Both versions are rejected, and the live probe reports the branch hours
as unavailable for this specific source fault.

- Authentication: none
- Last verified: 2026-12-23
