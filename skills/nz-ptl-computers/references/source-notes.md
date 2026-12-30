# PTL Computers

- Source: https://ptlcomputers.co.nz/e_store/commodity/search?type=Laptop
- Authentication: none
- Last verified: 2026-12-23

One GET. Category links use type and set per_page to the one-based page
number. Check the Displaying range because a page beyond the end can return
HTTP 200 and a backwards range. Match every commodity-list price and stock
to the EStore SKU printed in the card and linked by its image. Trimmed final
page fixture with substituted identifiers, title and counts.

The trimmed empty fixture comes from `?type=zzqxxvvq`. PTL displayed `1 - 0 of 0 product(s)` with an empty product list. The CLI still accepts only its named categories. Checked 26 December 2026.

The same unmatched type with `&per_page=2` displayed `21 - 0 of 0 product(s)`. That page is past the end (exit 2). A repeated first-page range on page two is inconsistent (exit 6).
