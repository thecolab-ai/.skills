# Playtech

- Primary source: https://playtech.co.nz/search
- Authentication: none
- Last verified: 2026-12-23

One GET for a product search. Check NZD, the query, page, total, card
count and consecutive positions. Strip tracking parameters from product
links. Use the accessible sale and regular price labels because the CSS
class names can suggest the reverse. Only report explicit availability
wording in titles, badges and the disabled Sold Out control.

The fixture uses trimmed card structure with invented products and values.

Robots.txt excludes collection URLs with sort_by, plus signs or multiple filters, which this lookup does not use.

A confirmed empty search succeeds (exit 0) with an empty results list. Availability remains unknown.

The empty fixture retains the title, currency, grid message and closing
tag from the product search for zzqxxyy on page 1 on 27 December 2026 NZDT.
