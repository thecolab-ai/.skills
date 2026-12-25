# Source notes

- Primary owner: Alice Cinemas (Curiouser and Curiouser Ltd)
- Primary source: https://alice.co.nz/
- Data licence: Alice reserves all rights. No open licence found.
- Declared outbound hosts: alice.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET for the homepage. No cache, pagination, date-picker requests
or ticket links. Isolate the requested tab and check the whole date heading
against Christchurch local time. Each film card supplies title, film link,
rating badge filename and optional classification note. Read every session
container and validate time labels before filtering. The fixture trims the
markup, omits ticket links and substitutes a fictional film and example times.
The [terms](https://alice.co.nz/terms-and-conditions/) give no open data licence.

No publication timestamp or fixed refresh schedule was found. JSON
meta.latest_data is the listed screening date, total counts all that day’s
sessions and returned counts matches. paging_complete covers the selected tab.
After midnight, yesterday’s tomorrow panel is usable only if its heading matches today’s local date.

A day the page says has no session times yet exits 0 with empty results.
Exit 2 means an invalid day or a title not listed that day, 4 blocked
or rate limited, 5 network failure, 6 unavailable, stale or changed listings.
Late in the evening the today tab can hold only a picture. That exits 6.
Errors include an error object and empty results in JSON.
