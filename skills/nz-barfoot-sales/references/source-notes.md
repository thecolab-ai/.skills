# Source notes

- Primary owner: Barfoot & Thompson
- Primary source: https://www.barfoot.co.nz/properties/residential/for-sale
- Data licence: Personal non-commercial use only, all rights reserved
- Declared outbound hosts: www.barfoot.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET of the suburb results path, with an optional page segment. Read
listings-json and listings-page-json attributes. Check requested suburb against
the heading, filter summary, public cards and links. Unrecognised suburbs may fall back to
all listings under a misleading heading. Verify both visible range strings,
card count, page index and neighbouring links before filtering. The site
specifies no update cadence.

Only include cards with explicit public flags, no First Look fields populated,
a matching reference and residential link, and no lease or sold flag. Use the
formatted area text only. Check duplicate references among public cards only.
Room and car counts of zero may be suppressed on the site. Missing and null
car counts also mean unknown. NextOpenHome
is the source timestamp, with no timezone conversion. Skip an isolated
bad card by public reference or page position. Multiple mismatched suburbs
or a page without a verified match can indicate a fallback search.
Do not retrieve photos, contacts, member content or individual listing pages.

Exit 2 covers invalid queries, mismatched suburbs, and out-of-range pages.
A verified zero on page one succeeds. Availability remains unknown. Exit 4 covers blocks and rate limits, 5 network failure, and 6
changed schema, ambiguous access, no verifiable public cards or inconsistent
paging. The fixture trims a real results component and substitutes sample
fields, IDs, address, counts and page sizes. No listing content is bundled.

Barfoot & Thompson robots.txt excludes Bytespider.
