# Source notes

- Primary owner: The Herdsman Market
- Primary source: https://theherdsman.com.au/shop/
- Data licence: Copyright The Herdsman Market. No commercial scraping or resale.
- Declared outbound hosts: theherdsman.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

GET the public WooCommerce Store API products collection, with either a keyword or exact slug. Search uses ascending product IDs, 25 products per page until a short page. An empty page is requested again with `_envelope=1`, which makes WordPress put `X-WP-Total` in the reply. That total must equal the products read. Six full pages, repeated IDs, invalid currencies and missing prices fail closed. Only public catalogue fields are selected.

Item mode verifies the product heading, page URL, offer, currency, stock label and price range against the HTML page. A slug can also return a child record. Require one parent and verify each extra child against its ID, slug and advertised variations. Match variation IDs against the Store API. Only accept an empty form value when the API confirms a null for the same attribute and variation. Use the option labels for each attribute code. Check the printed variant price against the raw value within half a cent. An omitted printed price requires an exact cent value. Flag expired offers with their end dates. A different structured offer count sets a partial warning even when the form and API IDs agree. For example, on 23 December the roast selectors included sliced options missing from both sets of variant records. No form submissions or cart links are followed.

On 23 December 2026 the site listed separate variants at both shared and distinct prices. The catalogue omitted pickup exceptions displayed elsewhere on the site. Stock alone cannot establish availability on a specific date. The fixture and test pages are synthetic examples of the observed fields because the store restricts reuse.
