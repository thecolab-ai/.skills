# Auckland Stadiums

- Authentication: none
- Last verified: 2026-12-23
- Source: https://www.aucklandstadiums.co.nz/whats-on
- Terms: https://aucklandunlimited.com/terms-conditions

One GET returns the event section without pagination or a declared count.
Check the event links against the cards, excluding the visitor membership
promotion. A new card type, pagination, missing fields, an empty section or
an unrecognised date fails closed (exit 6). No matches or invalid input exits
2. Access denial or rate limiting exits 4 and other fetch errors exit 5.

The date labels may omit a repeated month or year at the start of a range.
Retain the label alongside both ISO dates. The source does not state when
it last refreshed. No detail pages or ticket links are fetched.
The fixture uses trimmed page markup with substituted example values.
