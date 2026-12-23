# Directory search

- Search host: directory.familyservices.govt.nz
- Authentication: none
- Last verified: 2026-12-23

The [public directory](https://www.familyservices.govt.nz/) supplies
searchTerms and searchRegion to the directory subdomain's public
searchresultspublic.htm page. Region codes and labels come from the location
selector. Verify the echoed keywords, selected region, one-based range,
card count and provider IDs. A provider ID links directly to viewprovider.htm.
Local totals count tagged matches across the search. When absent they are
unknown. Paging is live and entries may move between requests.

MSD prints Last updated as day/month/year on each card. No refresh schedule
or verification of ongoing service is assumed. The fixture trims a real
card, substitutes an example excerpt and simulates a short final page.
Input or no matches exits 2, refusals and rate limits 4, network failures 5
and incomplete or unexpected results 6. Do not retry a rate limit.
