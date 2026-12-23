# Source notes

- Primary owner: eBus Nelson Tasman
- Primary source: https://ebus.nz/using-ebus/fares-and-zones/
- Data licence: No open reuse licence found
- Declared outbound hosts: ebus.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One request reads two HTML tables. Each has three zone-count columns.
The Bee Card table uses rowspan for infants and off-peak SuperGold and
for the four reduced-price categories. Cash has four independent rows.
Validate the row labels and spans before assigning a price to a category.
The transfer text, age note and area descriptions are separate page sections.

The fare page does not date either table. The conditions of carriage date
and the dated service change are not tariff dates. No automated booking or
Bee Card access. Fixtures use trimmed markup and synthetic values and notes.
