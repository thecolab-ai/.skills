# Source notes

- Primary owner: AB Lime Limited
- Primary source: https://ablime.co.nz/lime-and-blends/price-list
- Data licence: No open licence identified
- Declared outbound hosts: ablime.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One HTML page contains four products with eight bands followed by six blending and handling charges. Match line breaks in the band and price columns. In the charges table the same breaks can separate parts of one charge. The fixture keeps both tables with compact whitespace and removes contact links and page furniture. The site's robots.txt returned 404.

The product date is read in Pacific/Auckland. Reject a future date and warn if the list is over 400 days old. No update schedule is promised. The footer may carry a separate Christmas and New Year dispatch schedule.

Skip an unreadable band or charge. If the number of lines changes, skip the whole product to avoid assigning prices to the wrong bands. Check the table rosters and require readable entries in both tables, GST and rebate terms. Input errors exit 2, blocked requests 4, network failures 5 and invalid source content 6.
