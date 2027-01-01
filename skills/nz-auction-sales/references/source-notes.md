# Source notes

- Primary owner: AgentProp
- Primary source: https://agentprop.co.nz/sold
- Data licence: No open licence stated at https://agentprop.co.nz/terms
- Declared outbound hosts: agentprop.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET to the sold path with optional q and page parameters, or one GET to a selected local auction path. A verified first-page zero allows one further GET if removing accents and quotes or normalising spaces and dashes changes the query. On 27 December 2026 NZDT the site listed six matches for Otahuhu and zero for Ōtāhuhu. The response identifies the spelling used and cites the page that supplied the results.

The default sold page has a structured list but search cards carry the visible sale amounts. Confirm the search echo, sold filter, total, page and next link before reading Sold for amounts. Only accept detail pages with the expected canonical link, Sold at auction label and a dated auction header.

Read only the Sold for amount, ignoring any following CV badge. The dash
inside pc-none means the sale price is unknown. A sold detail can show
No bid log in the summary and a dash for the price. Return null for this
pair. Reject conflicting numeric prices. A separate detail summary may
give the bid count and opening bid. Skip malformed cards and repeated
links, identifying them by path or card position. A wholly unreadable page fails.

The fixture uses trimmed card, detail and paging markup with a substituted street, path and count. Run scripts/test_contract.py offline and scripts/smoke_test.py for live sales.

The empty fixture comes from `/sold?q=Zzxqvoid`. It includes the location, sold filter, zero total and the explicit empty message. Pager links may also use `/?outcome=sold` with the same location and page.
