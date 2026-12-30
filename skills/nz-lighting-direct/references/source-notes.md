# Source notes

- Primary owner: Lighting Direct Limited
- Primary source: https://lightingdirect.co.nz/
- Data licence: © Lighting Direct Limited. Use subject to website terms.
- Declared outbound hosts: lightingdirect.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read only the product page. Check its canonical URL, product path and
selected variant ID against the store availability panel. Ignore unrelated
product selectors further down the page. Match each card's visible name,
address and stock label against its data attributes. Check the service flag
against its group and the note about online collection. Never use the
unselected store banner, which includes hidden text for both states.

Use the city and postcode at the end of the displayed address for locality
matches. Check data-collect-only against the product delivery panel. Accept
the oversized item collection notice or the online order free shipping offer
only when the flag agrees. Other wording leaves the restriction unknown.
Exclude all copies of a repeated location ID even if one card is damaged.

The source gives no stock timestamp or independent store total. Total counts
refer to the showroom cards in the two published groups. The trimmed fixture
uses invented product and showroom details in the observed structure.

An empty showroom group is named in the note. Other groups still return their rows. If both lists are empty the command exits 6 because the hidden search message does not verify a showroom count.
