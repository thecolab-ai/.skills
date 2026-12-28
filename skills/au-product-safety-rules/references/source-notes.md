# Source notes

- Primary owner: Australian Competition and Consumer Commission
- Primary source: https://www.productsafety.gov.au/business/find-banned-products
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.productsafety.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public Drupal listing on each page advertises the psa_listing_search view,
listing_search_hazards_filter display and /views/ajax endpoint. Send one GET
with the ordinary XMLHttpRequest header. Without it the site can return only
a placeholder with counts. Request the ban or standard view with its own node
path and filter cards locally. No cookies or login. No stated refresh schedule.
The containing page modification time does not date the underlying entries.

Require all published items in a single response and unique links within the
chosen list. Reject pagination, unloaded views and count mismatches. Mark bad
cards partial, even when the remaining matches look complete. The test sample
keeps two real standard cards with images and controls removed and count adjusted.
Source: ACCC © Commonwealth of Australia. Based on ACCC data under CC BY 4.0
subject to https://www.productsafety.gov.au/about-us/using-our-website/disclaimer-and-copyright.
