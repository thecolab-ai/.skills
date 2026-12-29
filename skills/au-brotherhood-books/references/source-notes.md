# Source notes

- Primary owner: Brotherhood Books
- Primary source: https://www.brotherhoodbooks.org.au/
- Data licence: No open licence identified
- Declared outbound hosts: www.brotherhoodbooks.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public catalogue search GET with q set to a checked ISBN-13, followed
by at most one matching book page. Search can suggest similar numbers.
Verify the query heading, both totals, one exact link, canonical URL and
product details ISBN. Only use the grouped copy rows and AUD metadata.
The heading's stock applies to the listing. Compare each visible price to
its final price and use the copy's Year field even when the general
Publication Year differs. Never use related titles or starting prices.

No source refresh date or schedule is given. Omit latest_data. The cloud
test returned 403 and a residential connection served both pages. No login,
special headers or cookies. Reduced examples use selected factual fields,
placeholder labels and replacement copy IDs. No book descriptions or images.

[Terms](https://www.brotherhoodbooks.org.au/terms-conditions) address
condition descriptions and availability. Check permission for reuse.

An explicit no-results notice for the requested ISBN exits 0. Availability is unknown.

Only recognise suggestions in a “Did you mean” list inside the notice,
with matching labels and search URLs for other ISBNs. Do not follow them.
Check each identifiable copy separately. Repeated copy IDs are ambiguous.
A listing without any verified copies fails.
