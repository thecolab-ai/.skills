# Source notes

- Primary owner: Heartland Bank
- Primary source: https://www.heartland.co.nz/savings-and-deposits/interest-rates
- Data licence: Heartland Bank copyright. Non-commercial use only. No redistribution without written permission.
- Declared outbound hosts: www.heartland.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The page publishes a daily as-at date in the rates header. This isn't
the date of the last rate change. Accept today or yesterday in
Pacific/Auckland to allow for rollover. Reject older and future pages.
The account names and maturities are checked for missing rows. The
term table must have the frequency footnote and investment limits.
No login or customer information is used.

The fixture uses the table layout with synthetic values and notes.
