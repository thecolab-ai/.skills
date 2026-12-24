# Source notes

- Primary owner: Auckland Transport
- Primary source: https://at.govt.nz/bus-train-ferry/fares-and-discounts
- Data licence: © Auckland Transport. Personal, non-commercial use only. See SKILL.md.
- Declared outbound hosts: at.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one HTML page under the fares and discounts URL, using bus-and-train-fares or ferry-fares. Each page contains the full set of accordion panels. The at-mini-table attributes hold JSON columns and rows. Bind these to the surrounding panel, subtitle and data card. Table titles describe passengers on ferry pages and card titles describe payment types on the bus and train page.

Verified 12 tables across eight bus and train passenger groups and 105 tables across 19 ferry sections. Check for the full group set, expected fare axes, route text, concession paragraphs, last update and unexpected paging. Last updated is the publisher's page date. No stated refresh schedule. Fixtures use trimmed markup with substitute prices and notes.

See the [copyright statement](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement) and [platform terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use).
