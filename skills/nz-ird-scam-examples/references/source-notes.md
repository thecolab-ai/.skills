# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.ird.govt.nz/managing-my-tax/scams/latest-scams
- Second page: https://www.ird.govt.nz/managing-my-tax/scams/when-we-phone-you
- Data licence: Crown copyright, CC BY 4.0
- Declared outbound hosts: www.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30
- On that day both said "Last updated: 27 May 2026". 5 examples (3 email, 1 text,
  1 website), 2 text numbers and 17 phone numbers.
- Updated irregularly. Nothing on either page is dated except the page itself.
- `robots.txt` disallows only `/temp`, `/sitecore` and `/app_data`.
- [Security conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/security)
  ban automated tools on *authenticated* online services. These pages are public.

## Parsing

- Everything is read inside `#main-content`. The date is `.ir-latest-date-value`.
- Examples: `section.vignette`, title in `.vignette__header`. The channel comes from the
  `button.accordion-toggle` above it, for example "Text scam examples".
- Numbers: list items below the `h2` that names text messages or phone calls. The phone
  part is two separate lists, and separators vary ("0800 221 221– Child support").
- The alert email address on the numbers page is encoded in the HTML. It is not decoded or returned.
- Pictures of scam messages are not fetched. "(1)" in a sign refers to a mark on that picture.
- `--number` compares national spellings: `+64 4 832 5200` and `(04) 832 5200` are one number.
  A phone number without its area code is refused, since it would look unlisted.

## Failures

Exit 2 bad argument, 4 blocked or rate limited, 5 no answer, 6 page moved, cut off or changed
(no numbers of a kind, no examples, no update date). A single unreadable entry is counted and named
in `meta.skipped`, and the rest is still returned.

The test fixtures are the main content of both pages with pictures and email addresses removed.
