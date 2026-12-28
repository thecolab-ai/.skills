# Sources

[City of Sydney](https://cityofsydney.smartygrants.com.au/),
[City of Melbourne](https://melbourne.smartygrants.com.au/),
[Brisbane City Council](https://brisbane.smartygrants.com.au/),
[City of Adelaide](https://cityofadelaide.smartygrants.com.au/) and
[City of Perth](https://perth.smartygrants.com.au/) publish these listings.

Only the public index at each portal root is fetched, once per lookup.
No account, cache or application form is used. There is no stated refresh
schedule. The parser requires a matching council heading and consumes the
round cards between the current heading and the end-of-list script.
For an empty index it requires the council's own no-rounds notice
under Rounds. A missing list alone cannot confirm zero rounds.
The fixture retains the Melbourne layout and date text with substituted
titles and links.

- Authentication: none
- Last verified: 2026-12-27

Skip round dates that conflict with their section or one another and report their titles and count.
If multiple otherwise valid cards share a round URL, skip all of them.
Page order cannot resolve a conflicting deadline.
