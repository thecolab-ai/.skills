# Source notes

- Primary owner: Carparks.nz
- Primary source: https://carparks.nz/?view=list
- Data licence: Carparks.nz copyright, no open grant found
- Declared outbound hosts: carparks.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One read-only GET of the public list view. Check the advertised count against
all cards, distinct paths and detail links before local filtering. The
footer gives a separate park total which can disagree with the ad count.
Neither source explains that discrepancy. One listing can combine several
spaces, including future start dates. Current cards show available counts without totals. Private listings appear
without any advertised number available. Metered or hourly parking is
outside this feed. No publication or update dates on the cards.

Only visible amenity tags are matched. The extra count in a “+N more”
badge says nothing about which other facilities apply. No hidden data,
contacts, portal, API, payment or registration paths used.
[Robots](https://carparks.nz/robots.txt) allows the public list. The
footer links the [privacy policy](https://carparks.nz/privacy) and reserves
copyright. No separate list reuse terms were identified. The fixture
keeps the reduced live layout with synthetic ads and prices.

An intact empty grid with zero results and zero footer count exits 0. Missing or conflicting lists exit 6. A filter miss exits 2 on complete data or 6 if unreadable ads or unnamed amenities could hide a match.
