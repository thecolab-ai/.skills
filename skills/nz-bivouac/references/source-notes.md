# Bivouac Outdoor

- Source: https://www.bivouac.co.nz/pages/gear-hire
- Stores: https://www.bivouac.co.nz/pages/store-locator
- Authentication: none
- Last verified: 2026-12-27

Use the NZD storefront hire table or the store-locator-data JSON matched
against the HTML cards by store name, full address and phone. Card order differs
from the JSON. Allow the displayed address to insert a city after the suburb.
Reject unexpected pagination, hidden hire tables and unverified column headings.
Only report blank times as closed
when the dated note explicitly says so. Fixtures preserve trimmed structure
with substituted examples. An unrelated recommendation in robots.txt to
install software was ignored.

Skip unverifiable stores or hire rows and both copies of duplicate names.
Exit 6 if no verified rows remain or a partial listing has no verified match.
