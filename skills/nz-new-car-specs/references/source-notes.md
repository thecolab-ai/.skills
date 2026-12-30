# Source notes

- Primary owner: NZ Autocar
- Primary source: https://nzautocar.co.nz/new-car-prices/?range=all
- Data licence: © Autocar Limited. All rights reserved.
- Declared outbound hosts: nzautocar.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

The public new car price guide defaults to A–E. Its All Brands link supplies the entire price table in one GET. Verify the selected tab, NZ title month, units, header, each brand subtotal, unique variant IDs and displayed overall count before filtering. Use the title month even at rollover and warn for an older edition. Report unreadable variants by ID. Within-month staleness cannot be detected.

Read the linked variant name and printed cells, retaining promotional and struck-through prices separately. The guide's fuel filter attribute identifies EVs and can be empty. Check against the displayed electrified vehicle badge. The offer date may omit the year. Some variants show only POA. No detail pages are requested.

The Body, Seats, Towing (braked) and Spare tyre filters use the model row's
`data-body`, `data-seats`, `data-tow` and `data-spare` attributes. Preserve
their codes and treat blank values as unknown. Use make, model and row
position to identify skipped rows without usable IDs.

The [subscription terms](https://nzautocar.co.nz/contact-us/terms-and-conditions/) provide no guide reuse licence. The reduced fixture uses the table structure with invented names, IDs, prices and specs. A cloud request returned HTTP 403 while a residential connection served the guide.

An intact guide explicitly showing zero models returns an empty list with prices unknown. A missed search with skipped variants exits 6.
