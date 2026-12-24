# Source notes

- Primary owner: Department of Creative Industries, Tourism and Sport, Government of Western Australia
- Primary source: https://kidsport.dlgsc.wa.gov.au/find-a-club/
- Data licence: Commercial reuse requires prior written permission unless an exception applies
- Declared outbound hosts: kidsport.dlgsc.wa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23
The public finder uses GET /api/find-a-club-search/ with keyword,
kidsport=true, page and count=50. Check echoed keyword and page, total
and more-records flag. Reject potentially capped counts at 5,000. Only
return records marked Complete and KidSport Approved. Read PreferredName
with the same three replacements as the finder, Sports1 through Sports5
and Season. Suburb and LocalGovernment are directory fields. Do not
substitute private contact or address data for a missing suburb.

There is no source date or published update cadence in the response.
Only synthetic examples are bundled due to the department's copyright.
