# Source notes

- Primary owner: Boost Juice Bars
- Primary source: https://www.boostjuice.com.au/order
- Data licence: Boost Juice Bars. Personal non-commercial use only, no redistribution without express prior written consent.
- Declared outbound hosts: www.boostjuice.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One read-only GET. Decode the public Next.js JSON strings without running
JavaScript. Reject signs of pagination before counting listings.
Check the no-store prompt and section tabs against MenuContent.
Follow categories' productIds and each product's variationIds in source
order. Unreferenced products and extras are outside the visible menu.
Descriptions come from the parent product. A missing description alone
does not make the price and energy results partial. Size filtering uses
the first word of the variation display name, including a standalone
size code or a code followed by a product name.

The price field is integer Australian cents. Energy strings use KJ.
Cross-checked starting prices against the least expensive variant and
energy against the first listed variant on individual product pages.
The default menu gives no effective date or store availability guarantee.
No cache. Fixtures retain the response structure with invented items and
values. No third-party menu content is bundled.
