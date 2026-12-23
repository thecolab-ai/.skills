# Source notes

- Primary owner: New Plymouth District Council
- Primary source: https://npeventvenues.nz/Whats-On
- Data licence: © New Plymouth District Council. No open licence stated on What's On.
- Declared outbound hosts: npeventvenues.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the public What's On HTML and numbered ?page=N links. The current
layout has 12 cards per full page. Verify the current page marker and
number sequence on each response and reject duplicate event URLs.
A full page without navigation has uncertain completeness. No background
refresh or cache. Update cadence and listing publication dates are unknown.

The fixture uses the site's trimmed card and pagination markup with sample
values. Only displayed calendar dates are returned after checking the time
elements against their labels. The HTML time of day can refer to an endpoint
of a series. Do not treat it as an individual session time.
