# Source notes

- Primary owner: Jacana Energy
- Primary source: https://jacanaenergy.com.au/residential/pricing
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: jacanaenergy.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one HTML page from /residential/pricing or /business/pricing.
[Jacana Energy](https://jacanaenergy.com.au/about/electricity-pricing)
describes the NT Government pricing order. The CLI uses the validity
dates in the tariff section, including both endpoints in Australia/Darwin.
The separate solar section states no period. Check the single page's
headings, GST columns, periods, units and plan conditions before output.

The fixture uses the table layout with synthetic figures and abbreviated
conditions. No price schedule is bundled. Exit 2 for invalid input, 4
for a block or rate limit, 5 for unavailable and 6 for changed, expired
or incomplete pricing. Python needs the Australia/Darwin time zone.
