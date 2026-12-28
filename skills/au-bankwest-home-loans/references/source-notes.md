# Source notes

- Primary owner: Bankwest
- Primary source: https://open-api.bankwest.com.au/bwpublic/cds-au/v1/banking/products
- Data licence: Public CDR product data. General redistribution rights unconfirmed.
- Declared outbound hosts: open-api.bankwest.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Read the [Bankwest public product API](https://www.bankwest.com.au/support/open-banking/developers).
Request CURRENT residential mortgages with x-v 5. Require a single complete
catalogue and unique product identity. Read that ID at x-v 7 and check
identity and dates again. No update schedule assumed. Warn after 90 days
since lastUpdated. The API host returned HTTP 403 for robots.txt.

Rows preserve the bank's original rate objects. P1D is daily calculation,
P1M monthly application and P12M a 12-month term. Only the observed daily,
monthly-in-arrears basis is supported. Exclude conflicting pricing for
the same product, purpose, repayment, period, LVR and conditions.
On 27 December 2026 the fixed product page showed a reduced application
fee. The feed reported the reduced amount alongside a larger discount.
Preserve both fields and flag that a reduction may already be included.
The product pages described a 40% fixed offset and a 100% variable offset.
The Simple loan page listed a monthly offset charge per account. These
details were absent from the loan features and require a page recheck.
The published rates page covers principal and interest. Use the feed
for interest-only rates and keep the repayment type with every quote.

The fixture uses invented terms and amounts in the observed structure.

[CDR pagination](https://consumerdatastandardsaustralia.github.io/standards-archives/standards-1.35.1/#pagination)
requires zero pages for zero records. Check the returned self link against
the requested catalogue. The empty fixture is the live updated-since response.
The test accounts for that filter in the self link. A verified empty
home loan catalogue returns an empty list with exit 0.
