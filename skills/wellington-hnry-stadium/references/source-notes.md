# Hnry Stadium pages

- Authentication: none
- Last verified: 2026-12-23

One GET of https://www.hnrystadium.co.nz/events reads the unpaged calendar.
Category tabs repeat listings. Count unique event URLs and reject conflicting
copies. The event lookup makes one more GET, restricted to a listed link.
Check the title, calendar day and month, weekday and expiry before returning
the event page's full dates. Preserve the order of the Key timings section.
The fixture uses trimmed page structure with synthetic event text.

An unknown title or ID returns exit 2. Blocked requests return 4, network
errors 5, and inconsistent, expired or unrecognised pages 6.
