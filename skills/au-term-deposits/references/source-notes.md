# Source notes

- Primary owner: Bankwest, ME Bank and Bank of Queensland
- Primary source: https://open-api.bankwest.com.au/bwpublic/cds-au/v1/banking/products
- Data licence: Public CDR product data. General redistribution rights unconfirmed.
- Declared outbound hosts: open-api.bankwest.com.au, api.cds.mebank.com.au, api.cds.boq.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use [registered product hosts](https://api.cdr.gov.au/cdr-register/v1/all/data-holders/brands/summary)
for the current TERM_DEPOSITS catalogue (GET products, x-v 5, page-size 100).
Require a single complete page and a unique named product. Read that ID with
x-v 7. Check identity, effective dates and update timestamp. The response
keeps the original rate objects and product context. No fixed refresh
schedule assumed. Updates over 90 days old trigger a warning.

Cross-checked Bankwest's [rate table](https://www.bankwest.com.au/term-deposit)
and the terms, minimum deposit and maturity timing on the
[ME Go](https://www.mebank.com.au/term-deposits/) and
[myBOQ](https://www.boq.com.au/personal/bank-and-save/term-deposits)
pages. Those two pages load numeric rates dynamically. The API is the rate
source. Fixtures use invented IDs, figures and conditions.

The Bankwest FUTURE catalogue returned an empty products array, zero records
and pages and only a self link on 2026-12-26. The empty fixture retains that
link. A current lookup requires the same shape with a matching CURRENT link.
Missing rates on a listed product still fail.

Bankwest returned HTTP 403 for robots.txt.
