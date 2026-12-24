# Source notes

- Primary owner: Translink, Queensland Department of Transport and Main Roads
- Primary source: https://app.translink.com.au/tickets-and-fares/go-card/locations
- Data licence: Translink website copyright and third-party rights, no open licence assumed
- Declared outbound hosts: app.translink.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The finder uses a single GET to the retailer bounds endpoint, in the order
north, south, east, west, product, service. Product 1 means go card.
The page lists Buy (1), Top up (2), Get a refund (4) and Change expiry
date (5). Check both the numeric codes and published service labels.
The response array has no continuation token or authoritative count.
Return the array as listed and mark coverage partial. No geocoder,
account, map tiles or address search is used.

The fixture keeps the trimmed response shape and service vocabulary,
substituting example points, identifiers and business details.

Robots.txt excludes /api/ from crawling, including this endpoint. Check that your use is allowed.
