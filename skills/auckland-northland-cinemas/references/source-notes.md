# Source notes

The Playing Now pages use a public JSON array at each cinema's
`/api/movie/playing-now`. Published by
[Academy](https://www.academycinemas.co.nz/api/movie/playing-now),
[Bridgeway](https://www.bridgeway.co.nz/api/movie/playing-now),
[The Vic](https://www.thevic.co.nz/api/movie/playing-now) and
[Cathay](https://www.cathaycinemas.co.nz/api/movie/playing-now).

Authentication: none

Last verified: 2026-12-23

No cache. Update cadence unknown.

One response supplies the film list with nested sessionTimes. Reject a
changed container or a feed with only unreadable rows. An empty array or a feed without any verifiable sessions exits 6. Warn if all dates have passed.
Check session identifiers within that response only. Never follow booking
links. Preserve local calendar dates when converting am/pm times.
`latest_data` is the latest verified screening date. There is no paging
control. `paging_complete` covers just this feed.

The fixture keeps a trimmed response shape with substitute films,
identifiers and times. Terms are linked in SKILL.md. The MIT licence
applies to the code. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live check. Errors use the common envelope
with code 2 for invalid input or a confirmed filter miss on a populated list,
4 for blocking or throttling, 5 for network failure and 6 for unverifiable data.
