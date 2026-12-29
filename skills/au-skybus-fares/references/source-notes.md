# Source notes

- Primary owner: SkyBus
- Primary source: https://www.skybus.com.au/fares/
- Data licence: Copyright SkyBus. No open licence stated.
- Declared outbound hosts: www.skybus.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the route's HTML fare tables including destination panels hidden until selected. Match each data-zone option to its own table. Ignore crossed-out amounts and the per-direction teaser above the table. The two fixtures retain trimmed price cells and labels from Melbourne City and Avalon City (Werribee), omitting ticket links and contact details. Effective dates are absent.

An unexpected date marker, paging or an unrecognised table layout fails the lookup. Skip individual malformed fares and both sides of duplicate ticket labels within a table. The total counts table rows including skips. Child conditions from the separate Fare information list apply to the service as a whole. Only return them alone for an explicit Child lookup on a complete page with no Child price row.
