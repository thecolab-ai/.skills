# Source notes

- Primary owner: Product Safety New Zealand (Ministry of Business, Innovation and Employment)
- Primary source: https://www.productsafety.govt.nz/recalls
- Declared outbound hosts: www.productsafety.govt.nz
- Access mode: the public recall listing's own search, by ordinary GET requests
- Authentication: none. robots.txt does not restrict `/recalls`
- Last verified: 2026-12-22
- Update cadence: notices are added as they are published
- Reuse: text is CC BY 4.0, credit MBIE; photos, logos and site design are excluded
  (https://www.productsafety.govt.nz/about-us/copyright)

## Site search, checked live on 2026-12-22

| Parameter | Meaning |
|---|---|
| `q` | All words must appear somewhere in the notice, whole words only |
| `category` | Category number from the listing form. An unknown number is ignored and returns everything |
| `from`, `to` | Day/month/year. Year-month-day is ignored and returns everything |
| `resolved=1` | Adds recalls marked as resolved (1,641 becomes 1,655) |
| `start` | Offset; 12 notices a page |

The page states its total and repeats the words and category it used ("Found 35 results for "heater" in "all
categories""). The CLI compares that sentence and the notice dates with what it asked for, and exits 6 if they differ.

The index splits text on punctuation and omits single characters and tokens that mix letters with digits. The site
answers "Found 0 results" for `children's`, `e-scooter`, `2000W` and `S2068`. The CLI therefore splits words the same
way, reports any word it had to drop in `words_not_searched`, and exits 7 if nothing searchable is left.

`supplier` and `hazard` search the whole notice first, then open up to 40 of the matches to confirm the word is in that
section. Matches not confirmed or not opened are listed in `coverage.not_returned`.

The source does not publish an active/closed field on notices, so `active` exits 7. The site's "resolved" filter is
offered as `--include-resolved` and is not relabelled as active or closed.

## Parser and maintenance

Fixtures cover list metadata, the stated total, the category form, and detail-only supplier, identifier, hazard and
remedy sections. Layout changes fail closed with exit code 6.

A detail page counts as a notice only if its canonical address is the notice asked for, the site marks it `recallpage`, and
it has a recall date and filled-in hazard and what-to-do blocks. More than 100 notices sampled on 2026-12-22, from 2012 to 2026
and including resolved ones, all do. Anything else served with HTTP 200, such as a maintenance page, exits 6.

Source-owner expectations: bounded, sequential, read-only access; no accounts, submission, notification, booking,
payment, mutation, private-data enrichment, or automated contact flows.
