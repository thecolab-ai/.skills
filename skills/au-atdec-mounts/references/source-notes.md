# Source notes

- Primary owner: Atdec Pty Ltd
- Primary source: https://atdec.com.au/desk-mounts/
- Data licence: © Atdec Pty Ltd. Evaluation and purchase use. No republication.
- Declared outbound hosts: atdec.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The BigCommerce category template supplies a current page, total products,
a next link and 12 cards per full page. Its accessible page count describes
only the visible pagination links for longer lists. Check card positions
and reconcile the total with the verified page size and next link.
A layout or page size change can require revalidation.

Use the title link's actual `href`. Match each title with the embedded name
and the tax-inclusive amount with the same card's numeric price. Ignore
comments and content hidden by `hidden`, inline `display: none` or inline
`visibility: hidden`. External styles and scripts are not evaluated.
No colour swatch URLs, specs,
stock or related items are read. Fixtures use reduced card structure and
price facts with placeholder labels and URLs. [Rights](https://atdec.com.au/copyright)
remain with Atdec.

There is no source date, published update schedule or local cache.
Invalid input exits 2, access limits 4, other network failures 5 and
unverified pages 6. On pages after the first, Atdec's explicit no-products
notice without a product grid or total means the page is out of range
(exit 2). A missing total alone is a verification failure (exit 6).

Robots.txt asks for 10 seconds between requests. Each run reads one page.
