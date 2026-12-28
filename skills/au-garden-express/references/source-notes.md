# Source notes

- Primary owner: Garden Express Australia
- Primary source: https://gardenexpress.com.au/
- Data licence: No open licence identified
- Declared outbound hosts: gardenexpress.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Predictive search uses the public Shopify suggestions endpoint. A product
lookup reads both its store page and its JSON product record. Variant IDs,
option text, currency and displayed price must agree before quoting prices.
The selected option uses the stock panel. Other enabled options use the
variant badge if present. Disabled options carry the selector marker
separately because it does not distinguish seasonal unavailability.
The product climate widget's blocked state list is independent of these
stock labels. No climate assessment or shipping calculation is made.

Fixtures retain selected factual fields and reduced selector markup from
Daffodil Yellow Trumpet. Stock and prices vary seasonally.

The feed’s updated_at follows request time, so product and stock update dates are unknown.

The empty fixture is the full JSON reply to `q=zzqxv9002` on 26 December
2026 with a limit of five. Only the recorded empty products response
confirms no suggestions. A blank body or added error fields fail verification.
