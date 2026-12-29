# Source notes

- Primary owner: NSW Health
- Primary source: https://www.emergencywait.health.nsw.gov.au/
- Data licence: See NSW Health copyright notice in SKILL.md
- Declared outbound hosts: www.emergencywait.health.nsw.gov.au, rted-web-external.citc.health.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public page uses GetHospitalsPostcode for suggestions and
GetHospitalDetails/{id} for one hospital. Ignore surrounding hospitals
and postcode matches. No paging on the single detail. Verify the hospital
and facility IDs and withhold the answer for any current Outages item,
even one that may affect a different district.

Normalise accents, curly quotes and dashes before requesting suggestions.
After an empty response for a possible omitted possessive apostrophe, try
one shorter fragment and still match the full original query locally.
If the retry has only unrelated valid suggestions, retain the original
empty result and its URL. An unreadable suggestion with the same exact
name prevents selection. Report skipped malformed suggestions and detail
rows without a nonblank text facility ID.
Two identifiable detail rows remain ambiguous and fail verification.

Treat lastUpdatedDate as UTC as in the page script and return it in Sydney
time. These are changing snapshots with no guaranteed interval. Flag counts as historical if either the reported age or timestamp indicates two hours or more. Allow one minute of clock skew. Reject counts outside the supplied
threshold. The fixture trims a public Westmead response to the fields used.

The public site returned 404 for robots.txt and the data host refused it with HTTP 403, so API crawler rules are unverified.

On 26 December 2026 GetHospitalsPostcode returned [] for searchTerm=Zzqxvvtest
(empty-search.json) and two hospital suggestions for Westmead. The active
outage check returned {"d":{"results":[]}}. An empty suggestion list exits
0 only for the requested search. Waiting counts remain unknown.
