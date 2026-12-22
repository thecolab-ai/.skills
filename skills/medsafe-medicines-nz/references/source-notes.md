# Source notes

- Primary owner: Medsafe (Ministry of Health)
- Primary source: https://www.medsafe.govt.nz/DbSearch/
- Declared outbound hosts: www.medsafe.govt.nz. robots.txt disallows only `/fpdb/`
- Access mode: plain GET of server-rendered pages, no session
- Authentication: none
- Last verified: 2026-12-22
- Data terms: https://www.medsafe.govt.nz/other/siteinfo.asp. Personal, academic or clinical use with acknowledgement;
  commercial use needs Medsafe's written permission; data sheets and CMI belong to the sponsor

## Endpoints

| Page | Use |
|---|---|
| `/DbSearch/?qry=Product&ingr=NAME` | Products by active ingredient |
| `/DbSearch/?qry=Product&brand=NAME` | Products by trade name, including former names |
| `/DbSearch/InfoSearch?med=NAME&spon=COMPANY` | Data sheets and consumer leaflets; `spon` is optional |
| `/DbSearch/ProductDetail?Product_id=ID` | One product |

The parameters are undocumented. A wrong parameter name returns the empty search form with status 200, so the CLI
requires the results table and Medsafe's stated count, and exits 6 without them.

- Product search lists every match on one page. The CLI fails if the row count differs from the stated count.
- Document search shows 20 a page, and further pages need a live browser session. When there are more, the CLI repeats
  the search for each sponsor (up to 25) and reports `PARTIAL` if that still falls short.
- Searches match part of a word: "codeine" also finds dihydrocodeine. Check `active_ingredients`.
- File sizes on the site say MB where KB is meant, so they are left out.
- The "Revised" date on these pages belongs to the page, not the data. It appears even for a product that doesn't exist.
- `status_notification_date` is the date of the latest status change, not of a data sheet.
- Dates are day/month/year at source and ISO 8601 in the output.

## Status meanings

Medsafe's explanation is on the product search page. Beyond the table in `SKILL.md`:

- Approval lapsed: not available with no regulatory activity for more than five years, or provisional consent expired,
  or the sponsor says it is no longer distributed here.
- Excluded product: declared not to be a medicine or related product.
- Clinical trial: for clinical trial only. Export only: not to be marketed in New Zealand.
- File closed: the product was rationalised and earlier history may be on another file.
- NMA withdrawn: the applicant withdrew the new medicine application.

## Deliberately left out

Indications, leaflet text, doses, manufacturers, excipients, pack details and company addresses. They stay on Medsafe's
pages, which every record links to.

Source-owner expectations: bounded, sequential, read-only access; no accounts, submission or bulk download.
