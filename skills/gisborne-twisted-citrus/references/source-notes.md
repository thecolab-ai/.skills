# Source notes

- Primary owner: Twisted Citrus
- Primary source: https://twistedcitrus.co.nz/whats-in-season
- Data licence: Copyright Twisted Citrus. All rights reserved.
- Declared outbound hosts: twistedcitrus.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The unpaged in-season section has one tag and button per card. The season label and button must agree, and the two product links must match. A card can omit its SKU. The slug comes from the unique product link. No item or store update date is shown.

For a listed Available Now slug, a second public GET checks the linked product's JSON-LD name, URL, currency, offer and default price against the visible heading and selected pack. Size buttons contain embedded instalment markup. Extract only the one-off data-price per option. Skip and identify damaged cards or invalid non-default options. Duplicate links across cards invalidate both. Changed layouts, unverifiable default prices and no usable cards give exit 6. Expired offers carry a warning that current prices are unknown. Blocks or rate limits give 4 and network failures 5. The fixture trims a guide and Hass product to price fields, labels and notice. The test substitutes a future year to keep the valid case deterministic.
