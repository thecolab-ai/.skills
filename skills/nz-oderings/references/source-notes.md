# Reading the grid

- Primary source: https://www.oderings.co.nz/specials-seasonal-picks/specials-products-__I.710724
- Authentication: none
- Last verified: 2026-12-23

One GET retrieves the default Specials & Seasonal Picks HTML. No store selection,
stock check, sorting or further page requests are made. The CLI pairs each
product link with its card ID and reads the per-item NZ price. The hidden
comparison span can repeat the current price. Only a visible amount followed
by “now” and a matching sale marker count as a previous price.

The JSON envelope from `scripts/provenance.py` carries the source URL, retrieval
time and page conditions in `meta`. Compare `returned` (after filtering) with
`grid_count` (all cards). `skipped` identifies duplicate or unreadable cards by
position and item number where available. `total` is unknown, `partial` is true
and `paging_complete` is false.

Exit 2 indicates invalid input or no match on the parsed grid. Exit 4 indicates
a block or rate limit, 5 a fetch failure and 6 an unverifiable page or a miss
when some cards were skipped. Respect any `error.retry_after`.

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for the trimmed grid fixture followed by a single live request.
