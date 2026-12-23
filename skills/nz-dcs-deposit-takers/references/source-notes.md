# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/regulation-and-supervision/cross-sector-oversight/registers-of-entities-we-regulate/deposit-takers-that-offer-dcs-protected-deposits
- Data licence: Copyright Reserve Bank of New Zealand, attribution and accurate non-misleading reuse required.
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET of the RBNZ page with the required User-Agent
`RBNZ-Automated-Agent/TheColab/nz-dcs-deposit-takers`. Coordinate the
hourly limit across other requests. Stop on rate limits. Public search
engines must follow [robots.txt](https://www.rbnz.govt.nz/robots.txt).

The register has no stated update interval. Cross-check the displayed
and machine-readable dates. Reject dates more than 365 days old, future
dates, broken rows or duplicate names before filtering. The fixture
keeps three rows and the update from the register, © Reserve Bank of
New Zealand. Provider URLs are source data only.
