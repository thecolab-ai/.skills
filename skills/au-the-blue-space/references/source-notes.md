# Source notes

- Primary owner: The Blue Space
- Primary source: https://www.thebluespace.com.au/
- Data licence: No open data licence identified.
- Declared outbound hosts: www.thebluespace.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Predictive search uses the public Shopify suggestions endpoint. Product
checks the Australian storefront's JSON product record against its Ajax
product feed. Dollar strings and integer cents must agree by variant ID,
including comparison amounts. Check the option sets and minimum and maximum
prices. If individual pairs fail verification, keep only unique matches
within the published range and mark the result incomplete. Reject empty
variant feeds and lists of 250 or more because completeness is uncertain.
The storefront can regenerate timestamps on request. Product and price update dates are unknown. Fixtures use synthetic
values in the observed field structure.
