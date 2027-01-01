# Source notes

- Primary owner: The Ribbon Rose
- Primary source: https://www.ribbonrose.co.nz/
- Data licence: © Brook Cherith Ltd. All rights reserved.
- Declared outbound hosts: www.ribbonrose.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One read-only request to the NZ product page. Match ProductGroup offers
to the page's productData options by ID. Both must agree on NZD amount and
stock. Keep the unit from the selector and take the GST basis from the
footer. Do not infer quantity from stock flags. Dated offers, pre-sales,
coming soon and enquiry-only options are unsupported. No listing update
date is supplied. Review dates describe reviews only.

Read optional GTIN strings from the variant. Keep 8, 12, 13 or 14 digits
as published, without independent barcode verification. Other values
give null. Fetch only the base product page and apply the option ID
and text filters locally after pairing records.

The fixture uses trimmed page fields and sample labels. The option arrays
are in different orders to test the ID match.
