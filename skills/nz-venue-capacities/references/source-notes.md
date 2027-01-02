# Source notes

- Owner: NZ Venues, run by Fable NZ Ltd. A commercial directory in which venues advertise.
- Table: https://nzvenues.co.nz/capacities on nzvenues.co.nz. Nothing is cached.
- Dates: https://nzvenues.co.nz/sitemap.xml, `lastmod` for each venue page.
- Authentication: none
- Last verified: 2026-12-30
- Seen that day: 324 venues under 27 location labels, and the same 324 venue pages in the site map.

## Access

- robots.txt has explanatory comments only, with no exclusions. The terms (updated 12 September 2024) do not
  mention automated access. They bar people under 18 and give no warranty.
- **Health is `degraded` because the site's bot protection answers some requests.** In about 20 requests that day, one
  venue page came back as an HTTP 200 "One moment, please" check, two site map requests got HTTP 415, and one
  table request got a 12 KB page in place of the 147 KB table. Others seconds apart, with the same headers, worked.
- The skill sends two requests, a second apart, with the User-Agent
  `nz-venue-capacities/1.0 (read-only venue lookup bot)`. It does not retry a refusal, and reports it as blocked.
  Venue pages are not read. The library's shared fetcher does retry through a proxy if the user has set one up.

## Parsing and traps

- The table is `capacity-index-table`, headed Name, Location, Cocktail, Dining, Theatre, Meeting, Spaces.
- Large numbers have commas ("36,000").
- 0 is printed for a missing figure as well as for "not possible", so it is returned as null and named in
  `printed_as_zero`. No venue showed 0 for all four layouts.
- Capacities can differ too, in both directions. On the verification date Akarana's page listed rooms up to 350 cocktail
  and 180 meeting (table: 400 and 120), and the Embassy Theatre's rooms went up to 50 for meetings (table: 300).
  Wellington Racing Club's largest room matched the table. Layouts printed as 0 were absent from the room lists of the pages seen.
- The number of spaces can differ from the venue's own page: Awapuni Function Centre showed 9 in the table
  and 13 on its page.
- The site map doubles as a check that the table is complete. Venues it lists that the table lacks are reported.
- A `lastmod` can come from a bulk edit: 189 of the 324 fell in November 2026.
- Fixtures are ten real rows and their site map entries.
