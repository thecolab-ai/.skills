# Source notes

- Primary owner: ACT Government, Domestic Animal Services
- Primary source: https://www.cityservices.act.gov.au/pets-and-wildlife/dogs/adopt
- Data licence: ACT Government copyright, restricted reuse
- Declared outbound hosts: www.cityservices.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The single Canberra adoption page publishes a count and linked result
cards. Fetch it once per invocation. The host requests a 20-second crawl
delay in robots.txt. Leave at least 20 seconds between lookups. Do not
request cache refreshes. Profiles and hosted card photos are linked only.

ACT Government copyright limits use. The fixture retains page structure
and field labels with fictional names, dog details and profile URLs.
It includes no shelter photographs, descriptions or real adoption records.

The page metadata dates refer to the webpage. No effective dates for
individual dogs are given. Warn for pages generated over a day ago and reject times over
ten minutes ahead of local time. Verify the advertised total before
filtering. Keep separate dogs with the same name and distinct profile URLs.

If a filter finds no match and any records were skipped, the command exits 6.
A published count of zero with an empty listing exits 0 and warns that availability is unknown. A missing count, conflicting cards or unexpected listing content exits 6.
