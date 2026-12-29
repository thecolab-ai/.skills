# Source notes

- Primary owner: Ferguson Plarre Bakehouses
- Primary source: https://www.fergusonplarre.com.au/cakes-to-share
- Data licence: Personal, non-commercial use only. https://www.fergusonplarre.com.au/terms_and_conditions
- Declared outbound hosts: www.fergusonplarre.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public category request per lookup. The other paths on the same host
are /cupcakes, /lunch-pies-savouries, /small-pies-savouries and
/family-savouries. Check the canonical link, heading and visible range
against the count of product cards inside the listing section. Reject
multi-page results. Ignore promotional links outside the section.

Read price and crossed-out spans separately. The cake-slice icon marks
servings. No publication date or update cadence is stated. The fixture
keeps trimmed listing structure with synthetic products and prices.

Exit 2 for invalid input or no match, 4 for blocks or rate limits,
5 for network errors, 6 for unverifiable data. An incomplete category
without a verified match also exits 6. JSON uses scripts/provenance.py.
