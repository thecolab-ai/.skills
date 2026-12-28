# Source notes

- Primary owner: Bankwest
- Primary source: https://open-api.bankwest.com.au/bwpublic/cds-au/v1/banking/products
- Data licence: Public CDR product data. General redistribution rights unconfirmed.
- Declared outbound hosts: open-api.bankwest.com.au, www.bankwest.com.au (product links only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Use the [product API](https://www.bankwest.com.au/support/open-banking/developers)
with x-v 5 for CURRENT CRED_AND_CHRG_CARDS and x-v 7 for matching product IDs.
Require a complete single page with matching counts. Compare name, identity,
effective dates and update timestamps across catalogue and detail responses.
Keep each product's rates and fees together. An incomplete core disclosure
could otherwise make a card look cheaper. Preserve all introductory rows,
fee discounts, eligibility and limits. Keep selected feature records intact, including
the explanatory text and links for rewards and other benefits. Missing
detail responses (HTTP 404 or 410) count as skipped products. If no
matching detail can be verified, the command fails.

[Bankwest's rates and fees page](https://www.bankwest.com.au/rates/credit-card-rates)
distinguishes introductory offers from ongoing rates and lists annual fees
for new customers. No refresh cadence assumed. A product update older than
90 days triggers a warning. The API host returned HTTP 403 for robots.txt.
The fixture uses invented values and terms in the observed response shape.

Bankwest robots.txt excludes /search-results on the website. This lookup uses the separate product API.
