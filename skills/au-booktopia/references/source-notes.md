# Booktopia edition lookup

- Authentication: none
- Last verified: 2026-12-23

The public ISBN path redirects to the canonical book page. Expect the same
product code and URL in its page data and JSON-LD. Only accept one Booktopia
offer with an AUD price matching the displayed product's sale price. Omit
other formats, recommendation cards, RRP and instalment amounts.
No paging is involved. Keep the edition's publication date separate from
retrieval time. The page gives no observation date for its offer.

[robots.txt](https://www.booktopia.com.au/robots.txt) requests a 10-second
crawl delay. The lookup uses the book path and avoids search and filter URLs.
Direct requests from a cloud server returned HTTP 403 while the same website
served public pages from a residential connection.
