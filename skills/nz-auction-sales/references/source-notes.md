# Source notes

- Primary owner: AgentProp
- Primary source: https://agentprop.co.nz/sold
- Data licence: No open licence stated at https://agentprop.co.nz/terms
- Declared outbound hosts: agentprop.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET to the sold path with optional q and page parameters, or one GET to a selected local auction path. The default sold page has a structured list but search cards carry the visible sale amounts. Confirm the search echo, sold filter, total, page and next link before reading Sold for amounts. Only accept detail pages with the expected canonical link, Sold at auction label and a dated auction header.

Read only the Sold for amount, ignoring any following CV badge. The dash
inside pc-none means the sale price is unknown. A sold detail can show
No bid log in the summary and a dash for the price. Return null for this
pair. Reject conflicting numeric prices. Other malformed cards are skipped
with their paths. A wholly unreadable page fails.

The fixture uses trimmed card, detail and paging markup with a substituted street, path and count. Run scripts/test_contract.py offline and scripts/smoke_test.py for live sales.
