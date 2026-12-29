# Source notes

- Primary owner: Heathcote Appliances Limited
- Primary source: https://www.heathcotes.co.nz/
- Data licence: No open licence identified. Website terms linked in SKILL.md.
- Declared outbound hosts: www.heathcotes.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads the public product page. Match the JSON-LD SKU, offer URL,
NZD and price with the selected model, colour URL, unit and display prices
in the page's product data. Use its visible availability messages and
specifications. Skip internal inventory counts and other product suggestions.
Verify by comparing the displayed model, price, shipping wording and
specifications, including packaged dimensions. No category paging is used.
The fixture retains only relevant fields with synthetic values.
