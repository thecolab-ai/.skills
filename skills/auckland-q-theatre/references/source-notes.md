# Q Theatre

Source: https://www.qtheatre.co.nz/shows

Authentication: none

Last verified: 2026-12-27

One GET for the programme. The Drupal listing has an infinite scroll wrapper
but no next link or pager. Reject pagination and truncated lists. Read the
short event teasers only. Omit banners (which can include expired shows),
descriptions, photos, and unrelated links.

One additional GET for a requested show slug present in the index. Check
canonical URL and heading. Keep price and duration wording.
If a nested div makes either field ambiguous, mark that field unknown
and the response partial. Validate the
visible weekday, day, month and clock against each machine timestamp, the
local UTC offset and the main programme range. A missing performance block
marks the result partial. Cross-check linked shows in the dedicated child
event section against the programme by slug, title and date label. Exclude
recommendations and report unmatched child cards as skipped.
No ticketing pages fetched. Fixtures use trimmed markup and substitute data.

A complete empty programme exits 0. A filter miss exits 2 on a readable list or 6 if skipped cards could hide the match.
