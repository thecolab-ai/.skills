# Catalogue fields

The [API schema](https://littlebirdelectronics.com.au/public-api/v1/openapi.json)
documents GET products and GET products/{handle}. The search price and SKU
can refer to the first variant while the stock flag describes the whole
product. For example, on 23 December 2026 the Raspberry Pi 5 search price
was for the unavailable 1GB version. Its store page opened on the available
2GB version. Search deliberately leaves out these price and SKU fields.

The [Arduino sensor kit](https://littlebirdelectronics.com.au/products/little-bird-45-in-1-sensor-kit-for-arduino)
illustrates the quantity boundary. On that date its API quantity was 261.
The store showed 11 in the local warehouse and 250 at the supplier.
The public API gives no breakdown, stock timestamp or refresh schedule.

The fixtures retain only fields read from two public responses, a second
search page and a product with five variants. No descriptions or images
are included.

- Authentication: none
- Last verified: 2026-12-23
