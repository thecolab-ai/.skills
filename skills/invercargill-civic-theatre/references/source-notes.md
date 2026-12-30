# Source notes

- Primary owner: Invercargill City Council
- Primary source: https://www.icc.govt.nz/community/community-facilities/civic-theatre/02-whats-on-at-the-civic
- Data licence: Council copyright. Copying of Council documents allowed. Image restrictions apply.
- Declared outbound hosts: www.icc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One uncached public GET. The page lists a changing selection of shows.
No revision date or fixed cadence is stated. The council's UTC link,
local datetime with offset, day badge and visible start must agree.
End times are same-day local wall times where given. Past dates are
flagged. Warn when all returned dates are past. The optional `summary` is
the listing paragraph, with null for a missing paragraph. A warning names
unreadable listings. Reject a full page (20), changed paging markers, a
different page heading or a populated list with no readable cards.
The fixture trims the real markup
and substitutes show names and IDs.

Exit 2 indicates bad filters or no match in a populated calendar, 3 missing time zone data,
4 refusal or rate limiting (including 405), 5 other network errors,
and 6 a changed or incomplete page. Failures leave shows unknown.
See https://www.icc.govt.nz/terms-conditions for council copyright.

Invercargill’s robots.txt asks for seven seconds between requests, including separate runs.

On 26 December 2026 the [1–2 January 2030 calendar](https://www.icc.govt.nz/community/community-facilities/civic-theatre/02-whats-on-at-the-civic?startDate=2030-01-01&endDate=2030-01-02) supplied empty.html. The empty list has a visible “No events to display.” with class="" and hidden Load More. A blank list with the message hidden is unverified and exits 6.
