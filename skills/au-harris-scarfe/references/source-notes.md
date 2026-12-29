# Source notes

- Primary owner: Harris Scarfe
- Primary source: https://www.harrisscarfe.com.au/en-au/
- Data licence: Personal non-commercial use only. See SKILL.md.
- Declared outbound hosts: www.harrisscarfe.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read `/en-au/search/?text=...` with a single GET. Check the echoed
query and product count against the expected first page size, product
cards and pager. Requests with a page number can repeat the first page.
The same total can hide different first-page products. On 27 December 2026
`men's work socks` and `mens work socks` each listed 37 products but two
first-page products differed. Use `--literal` for the original query.

Use the visible price paragraphs on each card. The generic data-product-price
attribute can contain zero even for priced items. Check AUD currency metadata
and product link identity. Skip a card with an unknown label combination.
The update frequency is unknown. Fixtures retain trimmed page structure with
substitute product names, IDs and prices.

Robots.txt disallows automated access to the search path. Check that your use is permitted.

Report the count, positions and available names or codes of skipped cards on a partial page. The source total includes those cards.

A verified empty lookup exits 0. The source and retrieval time remain available even when no records are listed.

The trimmed empty fixture comes from `text=zzqxv9002+odd` on 26 December
2026. The description echoes the full phrase. The keywords field separates
words with commas. Check the description, zero count and empty results block.
The older fixture has only the keywords echo. In that layout the entire
query must match the keywords, with a zero count and an explicit no-results
message. A mismatched description or conflicting search input on an empty page fails verification.
