# Source notes

- Primary owner: Gearshop NZ
- Primary source: https://www.gearshop.co.nz/
- Data licence: No open data licence identified
- Declared outbound hosts: www.gearshop.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

One read-only GET per command. The NZ storefront identifies its active
currency as NZD. Product suggestions from `/search/suggest.json` carry
decimal dollar strings. The public `/products/{handle}.js` listing uses
integer cents. Use only its variant array for specific options.
Check price extrema, option values and availability against product-level
fields. Reject a response of 250 or more variants as potentially truncated.
No update cadence stated. The fixture follows the trimmed response shapes
with illustrative data.
