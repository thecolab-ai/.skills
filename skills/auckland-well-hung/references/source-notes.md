# Source notes

[Well Hung Artisan Butchery](https://wellhung.nz/wp-json/wc/store/v1/products)
publishes a WooCommerce Store API. See SKILL.md for terms.

Authentication: none

Last verified: 2026-12-27

Read the default product feed and its `type=variation` listing in ID order.
WordPress `_envelope=1` supplies X-WP-Total and X-WP-TotalPages with each
body. Verify counts on every page and stop on changing totals, short
pages or a feed exceeding 20 pages. The two feeds do not form an
atomic snapshot. No cache or update cadence is assumed.

Use only simple product or individual option prices. Verify the store
currency, decimal places, product link and parent/variation IDs. Never
assign the parent price range to a size. Retain the display suffix and
the shop's online flags. An unreadable record is named in the partial
results. A rejected parent can leave unmatched variation records.
With `--details`, read `short_description` from the product feed only.
Keep paragraph and list breaks in the plain text. A rejected description
counts once per matched product and leaves the verified offers intact.

The fixture uses the trimmed API layout and substitute catalogue data.
Run scripts/test_contract.py offline and scripts/smoke_test.py for a live
check. Exit 2 means invalid input or no match in a populated, readable catalogue. A miss with skipped rows exits 6. Exit 4 covers access blocks
and rate limits, 5 network failures and 6 unverifiable data.

A catalogue with zero products and zero variations returns an empty list with exit 0. Coverage remains unknown.
